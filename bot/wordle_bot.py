"""
Automated Wordle Solver Bot
============================
Registers with the Wordle server, creates a game, and solves it
using constraint-based filtering on the words.txt candidate list.

Scoring strategy: for each remaining candidate, count how many
*other* candidates share each of its letters (positionally and
globally). Picking the word that scores highest gives the best
expected reduction of the remaining candidate pool each turn.
"""

import requests
import sys
import time
import math
import random
from collections import defaultdict, Counter
from typing import Optional

BASE_URL = "https://wordle-api.we4shakthi.in"
WORDS_FILE = "words.txt"
BOT_NAME = "WordleSolverBot"


# ---------------------------------------------------------------------------
# Word loading
# ---------------------------------------------------------------------------

def load_words(path: str) -> list[str]:
    """Load all five-letter words from the word list file."""
    with open(path, "r") as f:
        words = [line.strip().lower() for line in f if line.strip()]
    # Keep only 5-letter words as a safety filter
    words = [w for w in words if len(w) == 5 and w.isalpha()]
    return words


# ---------------------------------------------------------------------------
# API client
# ---------------------------------------------------------------------------

class WordleClient:
    """Thin wrapper around the Wordle REST API."""

    def __init__(self, name: str = BOT_NAME):
        self.session = requests.Session()
        self.session.headers.update({"Content-Type": "application/json"})
        self.player_id: Optional[str] = None
        self.name = name

    def register(self) -> str:
        """POST /game/register — returns the player id."""
        resp = self.session.post(
            f"{BASE_URL}/game/register",
            json={"mode": "wordle", "name": self.name},
            timeout=15,
        )
        resp.raise_for_status()
        data = resp.json()
        self.player_id = data["id"]
        return self.player_id

    def create_game(self, overwrite: bool = True) -> dict:
        """POST /game/create — starts a fresh game."""
        if not self.player_id:
            raise RuntimeError("Not registered yet — call register() first.")
        resp = self.session.post(
            f"{BASE_URL}/game/create",
            json={"id": self.player_id, "overwrite": overwrite},
            timeout=15,
        )
        resp.raise_for_status()
        return resp.json()

    def guess(self, word: str) -> dict:
        """POST /game/guess — submits a guess, returns feedback."""
        if not self.player_id:
            raise RuntimeError("Not registered yet — call register() first.")
        resp = self.session.post(
            f"{BASE_URL}/game/guess",
            json={"id": self.player_id, "guess": word},
            timeout=15,
        )
        # 200 = ok guess, 422 = game error (already won / over / bad word)
        data = resp.json()
        data["status_code"] = resp.status_code
        return data


# ---------------------------------------------------------------------------
# Feedback parsing and candidate filtering
# ---------------------------------------------------------------------------

def apply_feedback(candidates: list[str], guess: str, feedback: str) -> list[str]:
    """
    Filter the candidate list to only words consistent with the
    R/Y/G feedback for the given guess.

    Handles duplicate letters according to standard Wordle rules:
    - G: letter is at this exact position.
    - Y: letter exists somewhere in the word but NOT at this position.
    - R: letter does NOT appear in the word beyond the counts already
         established by G/Y clues for that letter.
    """
    # Build constraints from the feedback
    green = {}   # position -> letter
    yellow = defaultdict(set)  # letter -> set of positions it is NOT at
    # Map: letter -> minimum required count (from G+Y), and
    #       exact_count[letter] -> True if the count is exact (some R seen)
    min_count: dict[str, int] = defaultdict(int)
    exact_count: dict[str, bool] = {}

    # First pass: collect G and Y counts per letter
    letter_feedback: dict[str, list[str]] = defaultdict(list)
    for i, (ch, fb) in enumerate(zip(guess, feedback)):
        letter_feedback[ch].append(fb)
        if fb == "G":
            green[i] = ch
        elif fb == "Y":
            yellow[ch].add(i)

    # Determine min_count and exact_count for each letter in the guess
    for ch, fbs in letter_feedback.items():
        g_count = fbs.count("G")
        y_count = fbs.count("Y")
        r_count = fbs.count("R")
        min_count[ch] = g_count + y_count
        # If any R appears for this letter, the total occurrences in the
        # answer is exactly g_count + y_count.
        if r_count > 0:
            exact_count[ch] = True

    def is_consistent(word: str) -> bool:
        # Green: exact position match
        for pos, ch in green.items():
            if word[pos] != ch:
                return False
        # Yellow: letter must exist but NOT at the excluded position
        for ch, bad_positions in yellow.items():
            for pos in bad_positions:
                if word[pos] == ch:
                    return False
        # Count constraints
        wcount = Counter(word)
        for ch, min_c in min_count.items():
            if wcount[ch] < min_c:
                return False
            if exact_count.get(ch) and wcount[ch] != min_c:
                return False
        return True

    return [w for w in candidates if is_consistent(w)]


# ---------------------------------------------------------------------------
# Scoring / word selection
# ---------------------------------------------------------------------------

def score_word(word: str, candidates: list[str]) -> float:
    """
    Score a word by its expected information gain.

    Strategy: for each letter at each position, count how many
    candidates share that letter at that position. A letter that
    appears in ~half the candidates gives maximum information.
    We use an entropy-inspired heuristic: sum of p*(1-p) across
    all 5 positions, where p = fraction of candidates sharing
    the letter at that position.

    Additionally reward words that contain many *distinct* letters
    (high coverage), which matters most when the candidate pool is large.
    """
    n = len(candidates)
    if n == 0:
        return 0.0

    score = 0.0
    for i, ch in enumerate(word):
        matches = sum(1 for c in candidates if c[i] == ch)
        p = matches / n
        score += p * (1 - p)  # maximised at p=0.5

    # Tie-break: prefer words with more unique letters (better coverage)
    score += len(set(word)) * 0.001
    return score


def choose_word(candidates: list[str], all_words: list[str], attempt: int) -> str:
    """
    Pick the best next guess.

    - On the first guess always use "crane" — a known strong opener
      with high letter coverage.
    - On subsequent guesses score every candidate and return the best.
    - If only one candidate remains, return it immediately.
    """
    if attempt == 1:
        return "crane"  # strong opener: covers C R A N E

    if len(candidates) == 1:
        return candidates[0]

    if len(candidates) <= 2:
        return candidates[0]

    # Score all remaining candidates against themselves
    best_word = max(candidates, key=lambda w: score_word(w, candidates))
    return best_word


# ---------------------------------------------------------------------------
# Single game logic
# ---------------------------------------------------------------------------

def play_game(client: WordleClient, all_words: list[str],
              game_num: int = 1, verbose: bool = True) -> dict:
    """
    Play a single Wordle game.

    Returns a dict with keys:
        won (bool), attempts (int), guesses (list), answer (str or None)
    """
    result = {"won": False, "attempts": 0, "guesses": [], "answer": None}

    # Create a fresh game (overwrite=True resets any previous game for this id)
    client.create_game(overwrite=True)

    candidates = all_words.copy()
    if verbose:
        print(f"\n{'='*50}")
        print(f"  Game #{game_num}  |  {len(candidates)} candidates loaded")
        print(f"{'='*50}")

    for attempt in range(1, 7):
        word = choose_word(candidates, all_words, attempt)
        result["guesses"].append(word)

        if verbose:
            print(f"  Attempt {attempt}/6 | Candidates: {len(candidates):>5} | Guess: {word.upper()}", end=" ")

        try:
            resp = client.guess(word)
        except requests.RequestException as e:
            print(f"\n  [ERROR] Network error on guess: {e}")
            break

        feedback = resp.get("feedback", "")
        message = resp.get("message", "")
        status = resp.get("status_code", 200)

        if verbose:
            print(f"| Feedback: {feedback}  ({message})")

        if not feedback:
            if verbose:
                print(f"  [ERROR] No feedback received. Message: {message}")
            break

        result["attempts"] = attempt

        # Win condition
        if feedback == "GGGGG":
            result["won"] = True
            result["answer"] = word
            if verbose:
                print(f"\n  ✓ Solved in {attempt} attempt(s)! Answer: {word.upper()}")
            break

        # Filter candidates using feedback
        candidates = apply_feedback(candidates, word, feedback)

        if verbose and len(candidates) <= 10:
            print(f"  Remaining candidates: {candidates}")

        if not candidates:
            if verbose:
                print("  [ERROR] No candidates left — something went wrong.")
            break

    else:
        # Exhausted all 6 attempts
        if verbose:
            print(f"\n  ✗ Failed to solve. Remaining candidates: {candidates[:10]}")

    return result


# ---------------------------------------------------------------------------
# Statistics run (1000 games)
# ---------------------------------------------------------------------------

def run_statistics(all_words: list[str], n_games: int = 1000, name: str = BOT_NAME):
    """Register once, then play n_games games, collecting statistics."""
    client = WordleClient(name=name)

    print(f"\nRegistering bot '{name}'...")
    player_id = client.register()
    print(f"Registered. ID: {player_id}")
    print(f"\nRunning {n_games} games...\n")

    wins = 0
    losses = 0
    total_attempts = 0
    attempt_distribution = Counter()
    failed_games = []

    for i in range(1, n_games + 1):
        result = play_game(client, all_words, game_num=i, verbose=False)

        if result["won"]:
            wins += 1
            total_attempts += result["attempts"]
            attempt_distribution[result["attempts"]] += 1
        else:
            losses += 1
            failed_games.append(result["guesses"])

        # Progress indicator
        if i % 100 == 0:
            avg = total_attempts / wins if wins else 0
            print(f"  Progress: {i}/{n_games}  |  Wins: {wins}  |  Avg attempts so far: {avg:.2f}")

        # Small delay to be respectful to the server
        time.sleep(0.05)

    # Print final stats
    print(f"\n{'='*50}")
    print(f"  FINAL STATISTICS ({n_games} games)")
    print(f"{'='*50}")
    print(f"  Games won:  {wins} / {n_games}  ({wins/n_games*100:.1f}%)")
    print(f"  Games lost: {losses} / {n_games}  ({losses/n_games*100:.1f}%)")
    if wins:
        print(f"  Avg guesses (wins only): {total_attempts/wins:.3f}")
    print(f"\n  Attempt distribution:")
    for k in sorted(attempt_distribution):
        bar = "█" * (attempt_distribution[k] // 5)
        print(f"    {k} guesses: {attempt_distribution[k]:>4}  {bar}")
    if failed_games:
        print(f"\n  Failed game last guesses (up to 5):")
        for fg in failed_games[:5]:
            print(f"    {', '.join(fg)}")
    print(f"{'='*50}\n")


# ---------------------------------------------------------------------------
# Single-game demo run
# ---------------------------------------------------------------------------

def run_single_game(all_words: list[str], name: str = BOT_NAME):
    """Register and play one game verbosely."""
    client = WordleClient(name=name)

    print(f"\nRegistering bot '{name}'...")
    player_id = client.register()
    print(f"Registered. ID: {player_id}")

    result = play_game(client, all_words, game_num=1, verbose=True)

    print(f"\nResult: {'WON' if result['won'] else 'LOST'} in {result['attempts']} attempt(s)")
    print(f"Guesses: {' → '.join(g.upper() for g in result['guesses'])}")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main():
    import argparse

    parser = argparse.ArgumentParser(
        description="Automated Wordle Solver Bot",
        formatter_class=argparse.RawTextHelpFormatter,
    )
    parser.add_argument(
        "--mode",
        choices=["single", "stats"],
        default="single",
        help=(
            "single  — play one game verbosely (default)\n"
            "stats   — play 1000 games and print statistics"
        ),
    )
    parser.add_argument(
        "--games",
        type=int,
        default=1000,
        help="Number of games to play in stats mode (default: 1000)",
    )
    parser.add_argument(
        "--name",
        type=str,
        default=BOT_NAME,
        help=f"Bot name to register with (default: {BOT_NAME})",
    )
    parser.add_argument(
        "--words",
        type=str,
        default=WORDS_FILE,
        help="Path to words.txt (default: words.txt)",
    )
    args = parser.parse_args()

    print(f"Loading words from '{args.words}'...")
    all_words = load_words(args.words)
    print(f"Loaded {len(all_words)} candidate words.")

    if args.mode == "single":
        run_single_game(all_words, name=args.name)
    elif args.mode == "stats":
        run_statistics(all_words, n_games=args.games, name=args.name)


if __name__ == "__main__":
    main()
