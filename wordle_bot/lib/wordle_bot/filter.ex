defmodule WordleBot.Filter do
  @moduledoc """
  Filters a candidate word list based on R/Y/G feedback from a guess.

  This server uses a simple, independent per-position feedback algorithm:

    G — letter at this position matches the answer exactly.
    Y — letter exists somewhere in the answer, but not at this position.
    R — letter does not appear anywhere in the answer.

  Each position is evaluated independently (no duplicate-letter deduplication),
  which simplifies the filter logic significantly.
  """

  @doc """
  Returns every word in `candidates` that is consistent with
  the R/Y/G `feedback` for the given `guess`.
  """
  @spec apply(list(String.t()), String.t(), String.t()) :: list(String.t())
  def apply(candidates, guess, feedback) do
    guess_chars    = String.graphemes(guess)
    feedback_chars = String.graphemes(feedback)
    pairs          = Enum.zip(guess_chars, feedback_chars)

    # Build the three constraint sets ----------------------------------------

    # green: %{position => letter}  — must match exactly
    greens =
      pairs
      |> Enum.with_index()
      |> Enum.filter(fn {{_ch, fb}, _i} -> fb == "G" end)
      |> Map.new(fn {{ch, _fb}, i} -> {i, ch} end)

    # yellow_letters: %{letter => MapSet of forbidden positions}
    # The letter MUST be in the word, but NOT at any of the yellow positions.
    yellows =
      pairs
      |> Enum.with_index()
      |> Enum.filter(fn {{_ch, fb}, _i} -> fb == "Y" end)
      |> Enum.reduce(%{}, fn {{ch, _fb}, i}, acc ->
        Map.update(acc, ch, MapSet.new([i]), &MapSet.put(&1, i))
      end)

    # red_letters: set of letters that are NOT in the answer at all.
    # A letter marked R at one position means it is absent entirely,
    # UNLESS it was also marked G or Y elsewhere in the same guess
    # (the server may mark a duplicate R when the count is exceeded).
    # For safety we exclude any letter that also appears as G or Y.
    green_yellow_letters =
      pairs
      |> Enum.filter(fn {_ch, fb} -> fb in ["G", "Y"] end)
      |> MapSet.new(fn {ch, _fb} -> ch end)

    reds =
      pairs
      |> Enum.filter(fn {_ch, fb} -> fb == "R" end)
      |> MapSet.new(fn {ch, _fb} -> ch end)
      |> MapSet.difference(green_yellow_letters)

    # Filter -----------------------------------------------------------------
    Enum.filter(candidates, &consistent?(&1, greens, yellows, reds))
  end

  # ---------------------------------------------------------------------------
  # Private
  # ---------------------------------------------------------------------------

  defp consistent?(word, greens, yellows, reds) do
    chars = String.graphemes(word)

    # 1. Green positions must match exactly
    greens_ok =
      Enum.all?(greens, fn {i, ch} -> Enum.at(chars, i) == ch end)

    # 2. Yellow letters must be present in the word, but NOT at their excluded positions
    yellows_ok =
      Enum.all?(yellows, fn {ch, bad_positions} ->
        Enum.member?(chars, ch) and
          Enum.all?(bad_positions, fn i -> Enum.at(chars, i) != ch end)
      end)

    # 3. Red letters must not appear in the word at all
    reds_ok =
      Enum.all?(reds, fn ch -> not Enum.member?(chars, ch) end)

    greens_ok and yellows_ok and reds_ok
  end
end
