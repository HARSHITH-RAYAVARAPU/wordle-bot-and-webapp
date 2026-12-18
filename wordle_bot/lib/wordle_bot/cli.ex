defmodule WordleBot.CLI do
  @moduledoc """
  Entry point for the Wordle Bot escript.

  Usage:
    ./wordle_bot [options]

  Options:
    --mode single|stats   single: play one verbose game (default)
                          stats:  play many games and print stats
    --games N             number of games in stats mode (default: 1000)
    --name NAME           bot name to register (default: WordleSolverBot)
    --words PATH          path to words.txt (default: words.txt)
    --help                print this message
  """

  alias WordleBot.{Client, Game, Stats, Words}

  @default_name "WordleSolverBot"
  @default_words "words.txt"
  @default_games 1000

  def main(args) do
    opts = parse_args(args)

    if opts[:help] do
      IO.puts(@moduledoc)
      System.halt(0)
    end

    mode      = opts[:mode]  || "single"
    name      = opts[:name]  || @default_name
    words_path = opts[:words] || @default_words
    n_games   = opts[:games] || @default_games

    case mode do
      "single" -> run_single(name, words_path)
      "stats"  -> Stats.run_with_progress(name, words_path, n_games)
      _ ->
        IO.puts("Unknown mode: #{mode}. Use --mode single or --mode stats")
        System.halt(1)
    end
  end

  # ---------------------------------------------------------------------------
  # Single-game demo
  # ---------------------------------------------------------------------------

  defp run_single(name, words_path) do
    IO.puts("\nLoading words from '#{words_path}'...")
    all_words = Words.load(words_path)
    IO.puts("Loaded #{length(all_words)} candidate words.")

    IO.puts("\nRegistering bot '#{name}'...")
    reg = Client.register(name)
    IO.puts("Registered. ID: #{reg.id}")

    result = Game.play(reg, all_words, true, 1)

    # Clean up temp cookie file
    if File.exists?(reg.cookie_file), do: File.rm(reg.cookie_file)

    IO.puts("\n#{String.duplicate("-", 54)}")
    IO.puts("  Result  : #{if result.won, do: "WON ✓", else: "LOST ✗"}")
    IO.puts("  Attempts: #{result.attempts}")
    IO.puts("  Guesses : #{result.guesses |> Enum.map(&String.upcase/1) |> Enum.join(" → ")}")
    IO.puts("  Feedback: #{Enum.join(result.feedbacks, " → ")}")
    IO.puts(String.duplicate("-", 54))
  end

  # ---------------------------------------------------------------------------
  # Argument parsing
  # ---------------------------------------------------------------------------

  defp parse_args(args), do: parse_args(args, %{})

  defp parse_args([], acc), do: acc
  defp parse_args(["--help"        | rest], acc), do: parse_args(rest, Map.put(acc, :help,  true))
  defp parse_args(["--mode",  v    | rest], acc), do: parse_args(rest, Map.put(acc, :mode,  v))
  defp parse_args(["--name",  v    | rest], acc), do: parse_args(rest, Map.put(acc, :name,  v))
  defp parse_args(["--words", v    | rest], acc), do: parse_args(rest, Map.put(acc, :words, v))
  defp parse_args(["--games", v    | rest], acc) do
    parse_args(rest, Map.put(acc, :games, String.to_integer(v)))
  end
  defp parse_args([unknown | rest], acc) do
    IO.puts(:stderr, "Unknown option: #{unknown}")
    parse_args(rest, acc)
  end
end
