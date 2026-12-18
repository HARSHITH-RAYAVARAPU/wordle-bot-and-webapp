defmodule WordleBot do
  @moduledoc """
  WordleBot — an automated solver for the Wordle API.

  Modules:
    WordleBot.Words   — loads the candidate word list from words.txt
    WordleBot.Client  — HTTP wrapper for /game/register, /game/create, /game/guess
    WordleBot.Filter  — filters candidates using R/Y/G feedback (handles duplicates)
    WordleBot.Solver  — picks the best next guess using positional entropy scoring
    WordleBot.Game    — drives a single game end-to-end
    WordleBot.Stats   — runs N games and prints win-rate / attempt distribution
    WordleBot.CLI     — escript entry point, parses --mode/--games/--name/--words
  """
end
