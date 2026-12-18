defmodule WordleBot.Game do
  @moduledoc """
  Orchestrates a single Wordle game session against the live server.

  Flow (mirrors the flowchart):
    Load candidates → Register → Create game →
    [loop] Guess → Read feedback → Filter candidates →
      All G? → Win
      No    → Guesses left? → loop
                            → Loss
  """

  alias WordleBot.{Client, Filter, Solver}

  @max_attempts 6

  @type result :: %{
          won: boolean(),
          attempts: non_neg_integer(),
          guesses: list(String.t()),
          feedbacks: list(String.t()),
          answer: String.t() | nil
        }

  @doc """
  Play one complete game.

  `reg`       — map returned by `Client.register/1`: %{id:, cookie_file:}
  `all_words` — full candidate list from words.txt
  `verbose`   — print per-attempt progress
  `game_num`  — displayed in the header when verbose is true
  """
  @spec play(map(), list(String.t()), boolean(), non_neg_integer()) :: result()
  def play(reg, all_words, verbose \\ true, game_num \\ 1) do
    _create_resp = Client.create_game(reg, true)

    candidates = all_words

    if verbose do
      IO.puts("\n#{String.duplicate("=", 54)}")
      IO.puts("  Game ##{game_num}  |  #{length(candidates)} candidates loaded")
      IO.puts(String.duplicate("=", 54))
    end

    play_loop(reg, all_words, candidates, 1, [], [], verbose)
  end

  # ---------------------------------------------------------------------------
  # Private — recursive game loop
  # ---------------------------------------------------------------------------

  defp play_loop(_reg, _all_words, _candidates, attempt, guesses, feedbacks, _verbose)
       when attempt > @max_attempts do
    %{won: false, attempts: @max_attempts, guesses: guesses, feedbacks: feedbacks, answer: nil}
  end

  defp play_loop(reg, all_words, candidates, attempt, guesses, feedbacks, verbose) do
    word = Solver.choose(candidates, attempt, all_words)
    new_guesses = guesses ++ [word]

    if verbose do
      IO.write(
        "  Attempt #{attempt}/#{@max_attempts} | " <>
          "Candidates: #{String.pad_leading(Integer.to_string(length(candidates)), 5)} | " <>
          "Guess: #{String.upcase(word)}"
      )
    end

    %{feedback: feedback, message: message, status: status} = Client.guess(reg, word)

    cond do
      is_nil(feedback) ->
        if verbose, do: IO.puts("  [ERROR] status=#{status} msg=#{message}")
        %{won: false, attempts: attempt, guesses: new_guesses, feedbacks: feedbacks, answer: nil}

      true ->
        new_feedbacks = feedbacks ++ [feedback]
        if verbose, do: IO.puts("  | Feedback: #{feedback}  (#{message})")

        if feedback == "GGGGG" do
          if verbose do
            IO.puts("\n  ✓ Solved in #{attempt} attempt(s)! Answer: #{String.upcase(word)}")
          end

          %{
            won: true,
            attempts: attempt,
            guesses: new_guesses,
            feedbacks: new_feedbacks,
            answer: word
          }
        else
          next_candidates = Filter.apply(candidates, word, feedback)

          if verbose and length(next_candidates) <= 10 do
            IO.puts("  Remaining candidates: #{inspect(next_candidates)}")
          end

          cond do
            next_candidates == [] ->
              if verbose, do: IO.puts("  [ERROR] No candidates remain — word not in list?")
              %{won: false, attempts: attempt, guesses: new_guesses, feedbacks: new_feedbacks, answer: nil}

            true ->
              play_loop(reg, all_words, next_candidates, attempt + 1, new_guesses, new_feedbacks, verbose)
          end
        end
    end
  end
end
