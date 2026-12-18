defmodule WordleBot.Words do
  @moduledoc """
  Loads and provides access to the candidate word list from words.txt.
  Only five-letter alphabetic words are kept.
  """

  @doc """
  Loads all valid five-letter words from the given file path.
  Returns a list of lowercase strings.
  """
  @spec load(String.t()) :: [String.t()]
  def load(path) do
    path
    |> File.stream!()
    |> Stream.map(&String.trim/1)
    |> Stream.map(&String.downcase/1)
    |> Stream.filter(&valid?/1)
    |> Enum.to_list()
  end

  @doc "Returns true if the word is exactly five lowercase alphabetic characters."
  @spec valid?(String.t()) :: boolean()
  def valid?(word) do
    String.length(word) == 5 and String.match?(word, ~r/^[a-z]{5}$/)
  end
end
