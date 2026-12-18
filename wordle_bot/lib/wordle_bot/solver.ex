defmodule WordleBot.Solver do
  @moduledoc """
  Chooses the best next guess from the remaining candidate pool.

  Strategy
  --------
  1. Attempt 1: always "crane" (proven strong opener).

  2. Attempts 2+, large pool (> 100 candidates):
     Score every remaining candidate with a fast positional-entropy
     heuristic and return the best. O(N) per word, very fast.

  3. Attempts 2+, medium pool (6–100 candidates):
     Minimax over a *capped* search pool: the top-200 candidates
     by positional entropy + all current candidates. This keeps the
     search to ~200×N simulations instead of 12,974×N.

  4. Attempts 2+, tiny pool (≤ 5 candidates):
     Minimax over the full word list to find the optimal discriminator.
     At ≤5 candidates the search is 12,974×5 = ~65k simulations — fast.

  5. Exactly 1 or 2 candidates: return first directly.
  """

  @first_guess "crane"

  # Thresholds
  @fast_entropy_threshold  100   # above this: entropy only
  @full_search_threshold     5   # at or below this: full 12k search
  @capped_search_size      200   # search pool cap for medium range

  @doc """
  Returns the best word to guess next.

  `attempt`    — 1-indexed.
  `candidates` — current filtered candidate list.
  `all_words`  — full word list.
  """
  @spec choose(list(String.t()), pos_integer(), list(String.t())) :: String.t()
  def choose(_candidates, 1, _all_words), do: @first_guess

  def choose([only], _attempt, _all_words), do: only

  def choose([first | _] = candidates, _attempt, _all_words)
      when length(candidates) <= 2, do: first

  def choose(candidates, _attempt, all_words) do
    n = length(candidates)

    cond do
      n > @fast_entropy_threshold ->
        best_by_entropy(candidates)

      n <= @full_search_threshold ->
        # Tiny pool — full search is cheap
        search_pool = (candidates ++ all_words) |> Enum.uniq()
        best_by_minimax(search_pool, candidates)

      true ->
        # Medium pool — minimax over top-200 entropy scorers + candidates
        top = candidates |> Enum.sort_by(&entropy_score(&1, candidates), :desc) |> Enum.take(@capped_search_size)
        search_pool = (candidates ++ top) |> Enum.uniq()
        best_by_minimax(search_pool, candidates)
    end
  end

  # ---------------------------------------------------------------------------
  # Entropy scoring (fast, O(N×5))
  # ---------------------------------------------------------------------------

  defp best_by_entropy(candidates) do
    Enum.max_by(candidates, &entropy_score(&1, candidates))
  end

  defp entropy_score(word, candidates) do
    n = length(candidates)
    chars = String.graphemes(word)

    pos_score =
      chars
      |> Enum.with_index()
      |> Enum.reduce(0.0, fn {ch, i}, acc ->
        matches = Enum.count(candidates, fn c -> String.at(c, i) == ch end)
        p = matches / n
        acc + p * (1 - p)
      end)

    # Slight bonus for distinct letters
    pos_score + (word |> String.graphemes() |> Enum.uniq() |> length()) * 0.001
  end

  # ---------------------------------------------------------------------------
  # Minimax scoring (accurate, O(pool×candidates))
  # ---------------------------------------------------------------------------

  defp best_by_minimax(search_pool, candidates) do
    candidate_set = MapSet.new(candidates)

    Enum.min_by(search_pool, fn word ->
      groups = Enum.group_by(candidates, &simulate_feedback(word, &1))
      sizes  = groups |> Map.values() |> Enum.map(&length/1)
      max_r  = Enum.max(sizes)
      avg_r  = Enum.sum(sizes) / length(candidates)
      is_non_candidate = if MapSet.member?(candidate_set, word), do: 0, else: 1
      {max_r, avg_r, is_non_candidate}
    end)
  end

  # ---------------------------------------------------------------------------
  # Feedback simulation (matches server's simple per-position algorithm)
  # ---------------------------------------------------------------------------

  @doc """
  Simulates R/Y/G feedback for a (guess, answer) pair using the server's
  simple per-position algorithm:
    G = guess[i] == answer[i]
    Y = guess[i] in answer (anywhere) AND guess[i] != answer[i]
    R = guess[i] not in answer
  """
  @spec simulate_feedback(String.t(), String.t()) :: String.t()
  def simulate_feedback(guess, answer) do
    guess_chars  = String.graphemes(guess)
    answer_chars = String.graphemes(answer)
    answer_set   = MapSet.new(answer_chars)

    guess_chars
    |> Enum.with_index()
    |> Enum.map(fn {ch, i} ->
      cond do
        ch == Enum.at(answer_chars, i) -> "G"
        MapSet.member?(answer_set, ch) -> "Y"
        true                           -> "R"
      end
    end)
    |> Enum.join()
  end
end
