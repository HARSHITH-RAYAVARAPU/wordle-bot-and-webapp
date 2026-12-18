defmodule WordleBot.Client do
  @moduledoc """
  HTTP client for the Wordle API.

  Uses curl under the hood (via System.cmd/3) because the server
  relies on an HttpOnly session cookie that Erlang's :httpc does not
  forward reliably.  curl handles Set-Cookie / Cookie round-trips
  transparently through a temporary cookie-jar file.

  Endpoints:
    POST /game/register  — obtain a player id + session cookie
    POST /game/create    — start (or restart) a game
    POST /game/guess     — submit a guess, receive R/Y/G feedback
  """

  @base_url "https://wordle-api.we4shakthi.in"

  # Each registration gets its own temp cookie-jar file so concurrent
  # registrations don't interfere (not needed for serial use, but safe).
  @type registration :: %{id: String.t(), cookie_file: String.t()}

  @type game_result :: %{
          feedback: String.t() | nil,
          message: String.t(),
          status: non_neg_integer()
        }

  # ---------------------------------------------------------------------------
  # Public API
  # ---------------------------------------------------------------------------

  @doc """
  Register the bot.  Returns %{id: ..., cookie_file: path}.
  The cookie_file is a temp file that curl will use/update on every
  subsequent call, keeping the session alive.
  """
  @spec register(String.t()) :: registration()
  def register(name) do
    cookie_file = Path.join(System.tmp_dir!(), "wordle_bot_#{:erlang.unique_integer([:positive])}.cookies")

    body = Jason.encode!(%{mode: "wordle", name: name})

    case curl_post("/game/register", body, cookie_file) do
      {:ok, %{status: 201, body: data}} ->
        %{id: data["id"], cookie_file: cookie_file}

      {:ok, %{status: status, body: data}} ->
        raise "Registration failed (HTTP #{status}): #{inspect(data)}"

      {:error, reason} ->
        raise "Registration error: #{inspect(reason)}"
    end
  end

  @doc """
  Create (or overwrite) a game.  Pass the registration map.
  Retries up to 3 times on transient errors.
  """
  @spec create_game(registration(), boolean()) :: map()
  def create_game(reg, overwrite \\ true, retries \\ 3)

  def create_game(%{id: id, cookie_file: cf} = reg, overwrite, retries) do
    body = Jason.encode!(%{id: id, overwrite: overwrite})

    case curl_post("/game/create", body, cf) do
      {:ok, %{body: data}} ->
        data

      {:error, _reason} when retries > 0 ->
        Process.sleep((4 - retries) * 1000)
        create_game(reg, overwrite, retries - 1)

      {:error, reason} ->
        raise "Create game error: #{inspect(reason)}"
    end
  end

  @doc """
  Submit a guess.  Returns %{feedback: "RGYGY", message: "...", status: 200}.
  Retries up to 3 times on transient network errors (SSL EOF, timeout, etc.)
  """
  @spec guess(registration(), String.t()) :: game_result()
  def guess(reg, word, retries \\ 3)

  def guess(%{id: id, cookie_file: cf} = reg, word, retries) do
    body = Jason.encode!(%{id: id, guess: word})

    case curl_post("/game/guess", body, cf) do
      {:ok, %{status: status, body: data}} ->
        %{feedback: data["feedback"], message: data["message"] || "", status: status}

      {:error, _reason} when retries > 0 ->
        backoff = (4 - retries) * 1000
        Process.sleep(backoff)
        guess(reg, word, retries - 1)

      {:error, reason} ->
        raise "Guess error: #{inspect(reason)}"
    end
  end

  # ---------------------------------------------------------------------------
  # Private — curl wrapper
  # ---------------------------------------------------------------------------

  defp curl_post(path, json_body, cookie_file) do
    url = @base_url <> path

    # Write body to a temp file so we don't have to escape it on the CLI
    body_file = Path.join(System.tmp_dir!(), "wordle_body_#{:erlang.unique_integer([:positive])}.json")
    File.write!(body_file, json_body)

    args = [
      "--silent",
      "--show-error",
      "--location",
      "--write-out", "\n%{http_code}",           # append status code on its own line
      "--cookie", cookie_file,                    # read cookies
      "--cookie-jar", cookie_file,                # write cookies back
      "--header", "Content-Type: application/json",
      "--header", "Accept: application/json",
      "--data", "@#{body_file}",
      url
    ]

    case System.cmd("curl", args, stderr_to_stdout: false) do
      {output, 0} ->
        File.rm(body_file)
        parse_curl_output(output)

      {output, exit_code} ->
        File.rm(body_file)
        {:error, {:curl_exit, exit_code, output}}
    end
  end

  # curl output: JSON body \n HTTP_STATUS_CODE
  defp parse_curl_output(output) do
    lines = String.split(String.trim(output), "\n")

    case List.last(lines) do
      nil ->
        {:error, :empty_response}

      status_str ->
        body_lines = Enum.drop(lines, -1)
        body_str = Enum.join(body_lines, "\n") |> String.trim()

        case Integer.parse(status_str) do
          {status, ""} ->
            case Jason.decode(body_str) do
              {:ok, parsed} -> {:ok, %{status: status, body: parsed}}
              {:error, _} -> {:error, {:bad_json, body_str}}
            end

          _ ->
            {:error, {:bad_status_line, status_str}}
        end
    end
  end
end
