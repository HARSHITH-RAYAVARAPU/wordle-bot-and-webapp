defmodule WordleBot.Stats do
  @moduledoc """
  Runs N games and prints aggregate statistics.
  """

  alias WordleBot.{Client, Game, Words}

  @default_games 1000
  # Polite delay between games (ms)
  @delay_ms 150

  @doc """
  Run `n_games` games with the given bot name and word list path.
  Prints a full statistics report at the end.
  """
  @spec run_with_progress(String.t(), String.t(), pos_integer()) :: :ok
  def run_with_progress(name, words_path, n_games \\ @default_games) do
    IO.puts("\nLoading words from '#{words_path}'...")
    all_words = Words.load(words_path)
    IO.puts("Loaded #{length(all_words)} candidate words.\n")

    IO.puts("Registering bot '#{name}'...")
    reg = Client.register(name)
    IO.puts("Registered. ID: #{reg.id}\n")
    IO.puts("Running #{n_games} games...\n")

    # Use Enum.reduce (iterative, no stack growth) with an accumulator tuple
    # {results_list, wins_so_far, attempts_total}
    {results, _wins, _total} =
      Enum.reduce(1..n_games, {[], 0, 0}, fn i, {acc, wins, attempts_total} ->
        result = safe_play(reg, all_words, i)

        new_wins = if result.won, do: wins + 1, else: wins
        new_total = if result.won, do: attempts_total + result.attempts, else: attempts_total

        if rem(i, 100) == 0 do
          avg_str =
            if new_wins > 0 do
              :io_lib.format("~.2f", [new_total / new_wins]) |> IO.iodata_to_binary()
            else
              "n/a"
            end
          IO.puts("  Progress: #{i}/#{n_games}  |  Wins: #{new_wins}/#{i}  |  Avg guesses: #{avg_str}")
        end

        Process.sleep(@delay_ms)
        {[result | acc], new_wins, new_total}
      end)

    print_report(Enum.reverse(results), n_games)

    # Clean up temp cookie file
    if File.exists?(reg.cookie_file), do: File.rm(reg.cookie_file)
    :ok
  end

  # ---------------------------------------------------------------------------
  # Private
  # ---------------------------------------------------------------------------

  # Plays one game, catching any exception so a single network error
  # doesn't abort the entire run.
  defp safe_play(reg, all_words, i) do
    try do
      Game.play(reg, all_words, false, i)
    rescue
      e ->
        IO.puts("  [WARN] Game #{i} error: #{Exception.message(e)}")
        %{won: false, attempts: 0, guesses: [], feedbacks: [], answer: nil}
    end
  end

  defp print_report(results, n_games) do
    wins   = Enum.filter(results, & &1.won)
    losses = Enum.filter(results, &(!&1.won))
    win_count  = length(wins)
    loss_count = length(losses)
    win_pct  = Float.round(win_count  / n_games * 100, 1)
    loss_pct = Float.round(loss_count / n_games * 100, 1)

    attempt_dist =
      wins
      |> Enum.group_by(& &1.attempts)
      |> Map.new(fn {k, v} -> {k, length(v)} end)

    avg_str =
      if win_count > 0 do
        total = wins |> Enum.map(& &1.attempts) |> Enum.sum()
        :io_lib.format("~.3f", [total / win_count]) |> IO.iodata_to_binary()
      else
        "n/a"
      end

    sep = String.duplicate("=", 54)

    IO.puts("\n#{sep}")
    IO.puts("  FINAL STATISTICS  (#{n_games} games)")
    IO.puts(sep)
    IO.puts("  Games won:   #{win_count} / #{n_games}  (#{win_pct}%)")
    IO.puts("  Games lost:  #{loss_count} / #{n_games}  (#{loss_pct}%)")
    IO.puts("  Avg guesses (wins): #{avg_str}")
    IO.puts("\n  Attempt distribution:")

    max_count = attempt_dist |> Map.values() |> Enum.max(fn -> 1 end)

    for k <- 1..6 do
      count   = Map.get(attempt_dist, k, 0)
      bar_len = if max_count > 0, do: round(count / max_count * 30), else: 0
      bar     = String.duplicate("█", bar_len)
      IO.puts("    #{k} guess(es): #{String.pad_leading(Integer.to_string(count), 4)}  #{bar}")
    end

    if loss_count > 0 do
      IO.puts("\n  Sample failed game guesses (up to 5):")
      losses
      |> Enum.take(5)
      |> Enum.each(fn r ->
        IO.puts("    #{Enum.join(r.guesses, " → ")}")
      end)
    end

    IO.puts(sep)
  end
end
