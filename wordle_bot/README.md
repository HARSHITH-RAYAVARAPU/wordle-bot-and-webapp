# Wordle Solver Bot (Elixir)

An automated bot that registers with the live Wordle API, creates games, and solves them using constraint-based filtering and minimax word selection — all in Elixir.

## Project Structure

```
wordle_bot/
├── mix.exs                        # project + deps (jason ~> 1.4)
├── run_bot.sh                     # launcher script (sets PATH automatically)
├── wordle_bot                     # compiled escript (after mix escript.build)
└── lib/
    └── wordle_bot/
        ├── words.ex               # loads & validates words.txt
        ├── client.ex              # HTTP wrapper (register / create / guess)
        ├── filter.ex              # R/Y/G feedback → candidate filtering
        ├── solver.ex              # minimax word selection
        ├── game.ex                # single game orchestration
        ├── stats.ex               # N-game statistics runner
        └── cli.ex                 # escript entry point (argument parsing)
```

## How It Works

```
Load words.txt (12,974 words)
        ↓
Register bot  POST /game/register  → id + session cookie
        ↓
Create game   POST /game/create
        ↓
┌─────────────────────────────────┐
│  Choose best word (Solver)      │
│  Submit guess  POST /game/guess │
│  Read R/Y/G feedback            │
│  Filter candidates (Filter)     │
│  All G? → WIN                   │
│  No + guesses left? → loop      │
│  No guesses left → LOSS         │
└─────────────────────────────────┘
```

### Solver Strategy

1. **Attempt 1** — always guess `CRANE` (high-frequency letters, no repeats).
2. **Attempts 2–6, large pool (> 50 candidates)** — score every remaining candidate using positional entropy; pick the word that most evenly splits the pool.
3. **Attempts 2–6, small pool (≤ 50 candidates)** — search the entire 12 k-word list via **minimax**: simulate every possible feedback for every word against every remaining candidate; pick the word that minimises the worst-case remaining pool size.

### Filter Logic

The server uses a simple per-position algorithm (not standard Wordle deduplication):
- **G** → letter must be at this exact position.
- **Y** → letter must exist somewhere in the word, but not at this position.
- **R** → letter must not appear in the word (unless it also appeared as G/Y elsewhere in the same guess).

## Setup

Elixir and Erlang must be installed. If you used the provided installer:

```bash
export PATH="$HOME/.elixir_install/elixir/bin:$HOME/.elixir_install/otp/bin:$PATH"
```

Install dependencies and build:

```bash
cd wordle_bot
mix deps.get
mix escript.build
```

## Usage

### Play one game (verbose)

```bash
./run_bot.sh --mode single --name "YourName" --words ../docs/words.txt
```

### Run statistics over N games

```bash
./run_bot.sh --mode stats --games 1000 --name "YourName" --words ../docs/words.txt
```

### All options

```
--mode single|stats   single = one verbose game (default)
                      stats  = N games + statistics report
--games N             number of games for stats mode (default: 1000)
--name NAME           bot registration name (default: WordleSolverBot)
--words PATH          path to words.txt (default: words.txt)
--help                print usage
```

## API Endpoints Used

| Method | Endpoint           | Purpose                  |
|--------|--------------------|--------------------------|
| POST   | /game/register     | Register bot, get id + cookie |
| POST   | /game/create       | Create / reset a game    |
| POST   | /game/guess        | Submit a guess, get feedback |

Base URL: `https://wordle-api.we4shakthi.in`

All requests after registration carry the session cookie automatically via a curl cookie-jar file.
