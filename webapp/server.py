"""
Wordle Bot Web Dashboard
========================
A local web server (http://localhost:8080) that lets you:
  - Play a single game and watch the bot solve it step-by-step
  - Run a stats batch and see live progress
  - View historical results

No external dependencies — pure Python 3 stdlib only.
"""

import http.server
import json
import os
import sys
import threading
import time
import subprocess
import urllib.request
import urllib.error
import tempfile
import re
from pathlib import Path

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

PORT       = int(os.environ.get("PORT", 8080))
BASE_URL   = "https://wordle-api.we4shakthi.in"
WORDS_FILE = str(Path(__file__).parent.parent / "docs" / "words.txt")
BOT_NAME   = "WordleWebBot"

# ---------------------------------------------------------------------------
# In-memory game state (shared across requests, protected by a lock)
# ---------------------------------------------------------------------------

state_lock = threading.Lock()
state = {
    "game":    None,   # current game dict
    "history": [],     # list of completed game dicts
    "stats":   None,   # batch stats run state
}

# ---------------------------------------------------------------------------
# Wordle logic (self-contained Python mirror of the Elixir bot)
# ---------------------------------------------------------------------------

def load_words():
    with open(WORDS_FILE) as f:
        return [w.strip().lower() for w in f if len(w.strip()) == 5 and w.strip().isalpha()]

ALL_WORDS = load_words()

def apply_feedback(candidates, guess, feedback):
    """Filter candidates using R/Y/G feedback (server's simple per-position algorithm)."""
    green_yellow = {ch for ch, fb in zip(guess, feedback) if fb in ("G", "Y")}
    reds   = {ch for ch, fb in zip(guess, feedback) if fb == "R"} - green_yellow
    greens = {i: ch for i, (ch, fb) in enumerate(zip(guess, feedback)) if fb == "G"}
    yellows = {}
    for i, (ch, fb) in enumerate(zip(guess, feedback)):
        if fb == "Y":
            yellows.setdefault(ch, set()).add(i)

    result = []
    for word in candidates:
        ok = True
        for i, ch in greens.items():
            if word[i] != ch:
                ok = False; break
        if not ok:
            continue
        for ch, bad_pos in yellows.items():
            if ch not in word:
                ok = False; break
            for p in bad_pos:
                if word[p] == ch:
                    ok = False; break
            if not ok:
                break
        if not ok:
            continue
        for ch in reds:
            if ch in word:
                ok = False; break
        if ok:
            result.append(word)
    return result

def entropy_score(word, candidates):
    n = len(candidates)
    if n == 0:
        return 0.0
    score = 0.0
    for i, ch in enumerate(word):
        matches = sum(1 for c in candidates if c[i] == ch)
        p = matches / n
        score += p * (1 - p)
    score += len(set(word)) * 0.001
    return score

def simulate_feedback(guess, answer):
    answer_set = set(answer)
    fb = []
    for i, ch in enumerate(guess):
        if ch == answer[i]:
            fb.append("G")
        elif ch in answer_set:
            fb.append("Y")
        else:
            fb.append("R")
    return "".join(fb)

def choose_word(candidates, attempt, all_words):
    if attempt == 1:
        return "crane"
    if len(candidates) <= 2:
        return candidates[0]
    n = len(candidates)
    if n > 100:
        return max(candidates, key=lambda w: entropy_score(w, candidates))
    if n <= 5:
        pool = list(dict.fromkeys(candidates + all_words))
    else:
        top = sorted(candidates, key=lambda w: entropy_score(w, candidates), reverse=True)[:200]
        pool = list(dict.fromkeys(candidates + top))

    cand_set = set(candidates)
    def minimax_key(word):
        groups = {}
        for ans in candidates:
            fb = simulate_feedback(word, ans)
            groups[fb] = groups.get(fb, 0) + 1
        sizes = list(groups.values())
        return (max(sizes), sum(sizes)/len(sizes), 0 if word in cand_set else 1)

    return min(pool, key=minimax_key)

# ---------------------------------------------------------------------------
# API client
# ---------------------------------------------------------------------------

def api_post(path, body, cookie_file):
    """POST to the Wordle API using curl (handles HttpOnly session cookie)."""
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
        json.dump(body, f)
        body_file = f.name
    try:
        args = [
            "curl", "--silent", "--show-error", "--location",
            "--write-out", "\n%{http_code}",
            "--cookie",     cookie_file,
            "--cookie-jar", cookie_file,
            "--header",     "Content-Type: application/json",
            "--header",     "Accept: application/json",
            "--data",       f"@{body_file}",
            BASE_URL + path,
        ]
        result = subprocess.run(args, capture_output=True, text=True, timeout=15)
        lines = result.stdout.strip().split("\n")
        status = int(lines[-1]) if lines else 0
        body_str = "\n".join(lines[:-1]).strip()
        return status, json.loads(body_str) if body_str else {}
    except Exception as e:
        return 0, {"error": str(e)}
    finally:
        os.unlink(body_file)

def register_bot(name=BOT_NAME):
    cf = tempfile.mktemp(suffix=".cookies")
    status, data = api_post("/game/register", {"mode": "wordle", "name": name}, cf)
    if status == 201:
        return data["id"], cf
    raise RuntimeError(f"Register failed: {data}")

def create_game(player_id, cookie_file):
    return api_post("/game/create", {"id": player_id, "overwrite": True}, cookie_file)

def make_guess(player_id, word, cookie_file):
    return api_post("/game/guess", {"id": player_id, "guess": word}, cookie_file)

# ---------------------------------------------------------------------------
# Game runner (runs in a background thread, updates shared state)
# ---------------------------------------------------------------------------

def run_single_game():
    game = {
        "id": None, "status": "running", "attempts": [],
        "won": None, "error": None, "candidates_count": len(ALL_WORDS)
    }
    with state_lock:
        state["game"] = game

    try:
        player_id, cookie_file = register_bot()
        game["player_id"] = player_id
        create_game(player_id, cookie_file)
        candidates = ALL_WORDS[:]

        for attempt in range(1, 7):
            word = choose_word(candidates, attempt, ALL_WORDS)
            status, resp = make_guess(player_id, word, cookie_file)
            feedback = resp.get("feedback", "")
            message  = resp.get("message", "")

            attempt_data = {
                "attempt": attempt, "word": word.upper(),
                "feedback": feedback, "message": message,
                "candidates_before": len(candidates),
            }

            if not feedback:
                game["status"] = "error"
                game["error"]  = message
                break

            candidates = apply_feedback(candidates, word, feedback)
            attempt_data["candidates_after"] = len(candidates)
            game["attempts"].append(attempt_data)
            game["candidates_count"] = len(candidates)

            if feedback == "GGGGG":
                game["won"]    = True
                game["status"] = "done"
                game["answer"] = word.upper()
                break
        else:
            game["won"]    = False
            game["status"] = "done"

        try:
            os.unlink(cookie_file)
        except Exception:
            pass

    except Exception as e:
        game["status"] = "error"
        game["error"]  = str(e)

    with state_lock:
        if game.get("status") == "done":
            state["history"].insert(0, {
                "won":      game["won"],
                "attempts": len(game["attempts"]),
                "answer":   game.get("answer", "?"),
                "guesses":  [a["word"] for a in game["attempts"]],
            })
            state["history"] = state["history"][:50]  # keep last 50


def run_stats_batch(n_games=100):
    stats = {
        "total": n_games, "done": 0, "wins": 0, "losses": 0,
        "total_attempts": 0, "status": "running",
        "dist": {str(i): 0 for i in range(1, 7)},
        "recent": [],
    }
    with state_lock:
        state["stats"] = stats

    try:
        player_id, cookie_file = register_bot(BOT_NAME + "_stats")
        candidates_base = ALL_WORDS[:]

        for i in range(1, n_games + 1):
            try:
                create_game(player_id, cookie_file)
                candidates = candidates_base[:]
                won = False
                attempt_num = 0
                last_word = ""

                for attempt in range(1, 7):
                    word = choose_word(candidates, attempt, ALL_WORDS)
                    last_word = word
                    _, resp = make_guess(player_id, word, cookie_file)
                    feedback = resp.get("feedback", "")
                    if not feedback:
                        break
                    candidates = apply_feedback(candidates, word, feedback)
                    attempt_num = attempt
                    if feedback == "GGGGG":
                        won = True
                        break

                with state_lock:
                    stats["done"] += 1
                    if won:
                        stats["wins"] += 1
                        stats["total_attempts"] += attempt_num
                        key = str(min(attempt_num, 6))
                        stats["dist"][key] = stats["dist"].get(key, 0) + 1
                    else:
                        stats["losses"] += 1
                    stats["recent"].insert(0, {
                        "game": i, "won": won,
                        "attempts": attempt_num,
                        "answer": last_word.upper() if won else "?",
                    })
                    stats["recent"] = stats["recent"][:20]

            except Exception as e:
                with state_lock:
                    stats["done"]   += 1
                    stats["losses"] += 1

            time.sleep(0.15)

        try:
            os.unlink(cookie_file)
        except Exception:
            pass

    except Exception as e:
        with state_lock:
            stats["status"] = "error"
            stats["error"]  = str(e)
        return

    with state_lock:
        stats["status"] = "done"


# ---------------------------------------------------------------------------
# HTTP handler
# ---------------------------------------------------------------------------

class Handler(http.server.BaseHTTPRequestHandler):

    def log_message(self, fmt, *args):
        pass  # suppress access log noise

    def send_json(self, data, status=200):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", len(body))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def send_html(self, html):
        body = html.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", len(body))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/" or self.path == "/index.html":
            self.send_html(HTML)
        elif self.path == "/api/state":
            with state_lock:
                self.send_json({
                    "game":    state["game"],
                    "history": state["history"],
                    "stats":   state["stats"],
                })
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self):
        if self.path == "/api/play":
            with state_lock:
                busy = state["game"] and state["game"].get("status") == "running"
            if busy:
                self.send_json({"error": "Game already running"}, 409)
                return
            threading.Thread(target=run_single_game, daemon=True).start()
            self.send_json({"started": True})

        elif self.path == "/api/stats":
            length = int(self.headers.get("Content-Length", 0))
            body   = json.loads(self.rfile.read(length) or b'{"n":100}')
            n      = int(body.get("n", 100))
            with state_lock:
                busy = state["stats"] and state["stats"].get("status") == "running"
            if busy:
                self.send_json({"error": "Stats run already in progress"}, 409)
                return
            threading.Thread(target=run_stats_batch, args=(n,), daemon=True).start()
            self.send_json({"started": True, "n": n})

        else:
            self.send_response(404)
            self.end_headers()

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()


# ---------------------------------------------------------------------------
# HTML / CSS / JS (single-file SPA)
# ---------------------------------------------------------------------------

HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Wordle Solver Bot</title>
<style>
  :root {
    --bg: #121213; --surface: #1a1a1b; --border: #3a3a3c;
    --text: #ffffff; --muted: #818384;
    --green: #538d4e; --yellow: #b59f3b; --red: #c0392b;
    --green-bright: #6aaa64; --yellow-bright: #c9b458;
    --accent: #538d4e;
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { background: var(--bg); color: var(--text); font-family: 'Segoe UI', system-ui, sans-serif; min-height: 100vh; }

  header {
    background: var(--surface); border-bottom: 1px solid var(--border);
    padding: 16px 24px; display: flex; align-items: center; gap: 12px;
  }
  header h1 { font-size: 1.4rem; font-weight: 700; letter-spacing: 2px; }

  .layout { display: grid; grid-template-columns: 1fr 1fr; gap: 20px; padding: 20px; max-width: 1200px; margin: 0 auto; }
  @media(max-width: 800px) { .layout { grid-template-columns: 1fr; } }

  .card { background: var(--surface); border: 1px solid var(--border); border-radius: 12px; padding: 20px; }
  .card h2 { font-size: 0.85rem; font-weight: 600; letter-spacing: 2px; color: var(--muted);
    text-transform: uppercase; margin-bottom: 16px; }

  .btn {
    display: inline-flex; align-items: center; gap: 8px;
    background: var(--green); color: #fff; border: none; border-radius: 8px;
    padding: 10px 20px; font-size: 0.9rem; font-weight: 600; cursor: pointer;
    letter-spacing: 0.5px; transition: opacity 0.15s;
  }
  .btn:hover { opacity: 0.85; }
  .btn:disabled { opacity: 0.4; cursor: not-allowed; }
  .btn.secondary { background: var(--border); }

  /* Wordle board */
  .board { display: flex; flex-direction: column; gap: 6px; align-items: center; margin: 16px 0; }
  .row { display: flex; gap: 6px; }
  .tile {
    width: 52px; height: 52px; border: 2px solid var(--border);
    border-radius: 4px; display: flex; align-items: center; justify-content: center;
    font-size: 1.3rem; font-weight: 700; letter-spacing: 1px;
    transition: background 0.3s, border-color 0.3s;
  }
  .tile.G { background: var(--green);  border-color: var(--green); }
  .tile.Y { background: var(--yellow); border-color: var(--yellow); }
  .tile.R { background: var(--red);    border-color: var(--red); color: #fff; }
  .tile.active { border-color: #818384; animation: pop 0.1s ease; }
  @keyframes pop { 0%,100%{transform:scale(1)} 50%{transform:scale(1.08)} }

  .status-pill {
    display: inline-block; padding: 4px 12px; border-radius: 999px;
    font-size: 0.75rem; font-weight: 600; letter-spacing: 1px;
  }
  .status-pill.running { background: #b59f3b22; color: var(--yellow-bright); }
  .status-pill.done.won { background: #538d4e22; color: var(--green-bright); }
  .status-pill.done.lost { background: #ff4a4a22; color: #ff6b6b; }
  .status-pill.waiting { background: var(--border); color: var(--muted); }

  .candidates { font-size: 0.8rem; color: var(--muted); margin-top: 8px; }
  .candidates span { color: var(--text); font-weight: 600; }

  /* Stats */
  .stat-grid { display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 12px; margin-bottom: 16px; }
  .stat-box { background: var(--bg); border-radius: 8px; padding: 12px; text-align: center; }
  .stat-box .val { font-size: 1.8rem; font-weight: 700; color: var(--green-bright); }
  .stat-box .lbl { font-size: 0.7rem; color: var(--muted); margin-top: 2px; letter-spacing: 1px; }

  .bar-chart { display: flex; flex-direction: column; gap: 6px; }
  .bar-row { display: flex; align-items: center; gap: 8px; font-size: 0.8rem; }
  .bar-row .label { width: 16px; text-align: right; color: var(--muted); }
  .bar-wrap { flex: 1; background: var(--bg); border-radius: 4px; height: 24px; overflow: hidden; }
  .bar-fill { height: 100%; background: var(--green); border-radius: 4px;
    display: flex; align-items: center; padding-left: 8px;
    font-size: 0.75rem; font-weight: 600; min-width: 28px;
    transition: width 0.6s ease; }

  .progress-track { background: var(--bg); border-radius: 999px; height: 8px; overflow: hidden; margin: 10px 0; }
  .progress-fill { height: 100%; background: var(--green); border-radius: 999px; transition: width 0.4s ease; }

  /* History */
  .history-list { display: flex; flex-direction: column; gap: 6px; max-height: 320px; overflow-y: auto; }
  .history-item {
    background: var(--bg); border-radius: 8px; padding: 10px 14px;
    display: flex; align-items: center; gap: 10px; font-size: 0.82rem;
  }
  .history-item .icon { font-size: 1rem; }
  .history-item .guesses { color: var(--muted); font-size: 0.75rem; margin-top: 2px; }
  .history-item .answer { font-weight: 700; letter-spacing: 1px; }

  .input-row { display: flex; gap: 8px; align-items: center; margin-bottom: 14px; }
  .input-row input {
    background: var(--bg); border: 1px solid var(--border); border-radius: 8px;
    color: var(--text); padding: 8px 12px; font-size: 0.9rem; width: 80px;
  }
  .log-box {
    background: var(--bg); border-radius: 8px; padding: 10px 12px;
    max-height: 160px; overflow-y: auto; font-size: 0.75rem;
    color: var(--muted); line-height: 1.6; font-family: monospace;
  }
</style>
</head>
<body>

<header>
  <div>🟩</div>
  <h1>WORDLE SOLVER BOT</h1>
</header>

<div class="layout">

  <!-- Single Game Card -->
  <div class="card">
    <h2>Single Game</h2>
    <div style="display:flex;gap:10px;align-items:center;margin-bottom:12px;">
      <button class="btn" id="playBtn" onclick="startGame()">▶ Play Game</button>
      <span id="gameStatus" class="status-pill waiting">IDLE</span>
    </div>
    <div class="board" id="board"></div>
    <div class="candidates" id="candidatesInfo"></div>
  </div>

  <!-- Stats Card -->
  <div class="card">
    <h2>Batch Statistics</h2>
    <div class="input-row">
      <input type="number" id="nGames" value="50" min="1" max="1000">
      <button class="btn" id="statsBtn" onclick="startStats()">▶ Run Stats</button>
    </div>
    <div id="statsProgress" style="display:none;">
      <div class="progress-track"><div class="progress-fill" id="progressFill" style="width:0%"></div></div>
      <div style="font-size:0.78rem;color:var(--muted);margin-bottom:12px;" id="progressLabel">0 / 0 games</div>
    </div>
    <div class="stat-grid" id="statGrid">
      <div class="stat-box"><div class="val" id="sWins">—</div><div class="lbl">WINS</div></div>
      <div class="stat-box"><div class="val" id="sWinPct">—</div><div class="lbl">WIN RATE</div></div>
      <div class="stat-box"><div class="val" id="sAvg">—</div><div class="lbl">AVG GUESSES</div></div>
    </div>
    <div class="bar-chart" id="barChart"></div>
  </div>

  <!-- History Card -->
  <div class="card">
    <h2>Recent Games</h2>
    <div class="history-list" id="historyList">
      <div style="color:var(--muted);font-size:0.85rem;">No games played yet.</div>
    </div>
  </div>

  <!-- Live Log Card -->
  <div class="card">
    <h2>Live Log</h2>
    <div class="log-box" id="logBox">Waiting for activity...</div>
  </div>

</div>

<script>
  let polling = null;

  function log(msg) {
    const box = document.getElementById('logBox');
    const ts = new Date().toLocaleTimeString();
    box.textContent = `[${ts}] ${msg}\\n` + box.textContent;
    if (box.textContent.length > 4000) box.textContent = box.textContent.slice(0, 4000);
  }

  function startGame() {
    fetch('/api/play', {method:'POST'})
      .then(r => r.json())
      .then(d => {
        if (d.error) { log('Error: ' + d.error); return; }
        log('Game started — bot is thinking...');
        document.getElementById('playBtn').disabled = true;
        startPolling();
      });
  }

  function startStats() {
    const n = parseInt(document.getElementById('nGames').value) || 50;
    fetch('/api/stats', {
      method:'POST',
      headers:{'Content-Type':'application/json'},
      body: JSON.stringify({n})
    })
    .then(r => r.json())
    .then(d => {
      if (d.error) { log('Error: ' + d.error); return; }
      log(`Stats run started: ${n} games`);
      document.getElementById('statsBtn').disabled = true;
      document.getElementById('statsProgress').style.display = 'block';
      startPolling();
    });
  }

  function startPolling() {
    if (polling) return;
    polling = setInterval(fetchState, 1500);
  }

  function fetchState() {
    fetch('/api/state')
      .then(r => r.json())
      .then(renderState)
      .catch(() => {});
  }

  function renderState(s) {
    renderGame(s.game);
    renderHistory(s.history);
    renderStats(s.stats);

    const gameBusy  = s.game  && s.game.status  === 'running';
    const statsBusy = s.stats && s.stats.status === 'running';

    document.getElementById('playBtn').disabled  = gameBusy;
    document.getElementById('statsBtn').disabled = statsBusy;

    if (!gameBusy && !statsBusy) {
      clearInterval(polling);
      polling = null;
    }
  }

  function renderGame(game) {
    const board  = document.getElementById('board');
    const status = document.getElementById('gameStatus');
    const info   = document.getElementById('candidatesInfo');

    if (!game) {
      status.className = 'status-pill waiting';
      status.textContent = 'IDLE';
      return;
    }

    if (game.status === 'running') {
      status.className = 'status-pill running';
      status.textContent = 'THINKING…';
    } else if (game.status === 'done') {
      if (game.won) {
        status.className = 'status-pill done won';
        status.textContent = `SOLVED in ${game.attempts.length}`;
      } else {
        status.className = 'status-pill done lost';
        status.textContent = 'FAILED';
      }
    }

    // Build board
    const rows = [];
    for (let i = 0; i < 6; i++) {
      const a = game.attempts[i];
      const row = document.createElement('div');
      row.className = 'row';
      for (let j = 0; j < 5; j++) {
        const tile = document.createElement('div');
        tile.className = 'tile';
        if (a) {
          tile.textContent = a.word[j];
          tile.classList.add(a.feedback[j]);
          if (i === game.attempts.length - 1 && game.status === 'running') tile.classList.add('active');
        }
        row.appendChild(tile);
      }
      rows.push(row);
    }
    board.innerHTML = '';
    rows.forEach(r => board.appendChild(r));

    // Candidates info
    const last = game.attempts[game.attempts.length - 1];
    if (last) {
      info.innerHTML = `Remaining candidates after last guess: <span>${last.candidates_after ?? game.candidates_count}</span>`;
    }

    // Log new attempts
    if (last && game.status === 'running') {
      log(`Guess ${last.attempt}: ${last.word} → ${last.feedback} | ${last.candidates_before}→${last.candidates_after ?? '?'} candidates`);
    }
    if (game.status === 'done' && game.won) {
      log(`✓ SOLVED: ${game.answer} in ${game.attempts.length} attempts`);
    }
  }

  function renderHistory(history) {
    const list = document.getElementById('historyList');
    if (!history || !history.length) return;
    list.innerHTML = history.map(h => `
      <div class="history-item">
        <div class="icon">${h.won ? '🟩' : '🟥'}</div>
        <div>
          <div>
            <span class="answer">${h.answer}</span>
            <span style="color:var(--muted);margin-left:8px;">${h.won ? h.attempts + ' guesses' : 'failed'}</span>
          </div>
          <div class="guesses">${h.guesses.join(' → ')}</div>
        </div>
      </div>
    `).join('');
  }

  function renderStats(stats) {
    if (!stats) return;

    const done  = stats.done  || 0;
    const total = stats.total || 1;
    const wins  = stats.wins  || 0;
    const losses= stats.losses|| 0;
    const pct   = done > 0 ? (wins / done * 100).toFixed(1) : '—';
    const avg   = wins > 0 ? (stats.total_attempts / wins).toFixed(2) : '—';

    document.getElementById('sWins').textContent    = wins;
    document.getElementById('sWinPct').textContent  = pct + (pct !== '—' ? '%' : '');
    document.getElementById('sAvg').textContent     = avg;

    document.getElementById('progressFill').style.width = (done / total * 100) + '%';
    document.getElementById('progressLabel').textContent = `${done} / ${total} games  |  ${wins} wins  |  ${pct}% win rate`;

    // Bar chart
    const dist = stats.dist || {};
    const maxVal = Math.max(1, ...Object.values(dist));
    const chart = document.getElementById('barChart');
    chart.innerHTML = [1,2,3,4,5,6].map(k => {
      const count = dist[String(k)] || 0;
      const pct   = (count / maxVal * 100).toFixed(1);
      return `
        <div class="bar-row">
          <div class="label">${k}</div>
          <div class="bar-wrap">
            <div class="bar-fill" style="width:${pct}%">${count}</div>
          </div>
        </div>`;
    }).join('');

    if (stats.status === 'done') {
      document.getElementById('statsBtn').disabled = false;
      log(`Stats complete: ${wins}/${total} wins (${pct}%), avg ${avg} guesses`);
      document.getElementById('statsProgress').style.display = 'none';
    }
  }

  // Start polling immediately
  fetchState();
  setInterval(fetchState, 3000);
</script>
</body>
</html>
"""

# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    server = http.server.ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    print(f"\n  Wordle Bot Dashboard")
    print(f"  ────────────────────────────────")
    print(f"  Open: http://localhost:{PORT}")
    print(f"  Words: {WORDS_FILE}")
    print(f"  Press Ctrl+C to stop\n")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
