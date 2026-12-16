
defmodule WordleBot.Game do

  def check_guess(guess, answer) do

    guess = String.graphemes(guess)
    answer = String.graphemes(answer)

    counts =
      answer
      |> Enum.with_index()
      |> Enum.reduce(%{}, fn {letter, index}, acc ->
        if Enum.at(guess, index) != letter do
          Map.update(acc, letter, 1, &(&1 + 1))
        else
          acc
        end
      end)

    {result, _} =
      Enum.zip(guess, answer)
      |> Enum.map_reduce(counts, fn {g, a}, remaining ->
        cond do
          g == a ->
            {:green, remaining}

          Map.get(remaining, g, 0) > 0 ->
            {:yellow, Map.update!(remaining, g, &(&1 - 1))}

          true ->
            {:gray, remaining}
        end
      end)

    result
  end

end
