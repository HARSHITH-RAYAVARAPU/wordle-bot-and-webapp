defmodule WordleBot.MixProject do
  use Mix.Project

  def project do
    [
      app: :wordle_bot,
      version: "1.0.0",
      elixir: "~> 1.14",
      start_permanent: Mix.env() == :prod,
      deps: deps(),
      escript: [main_module: WordleBot.CLI]
    ]
  end

  def application do
    # inets and ssl are started manually in CLI.main/1 so httpc is available
    [extra_applications: [:logger, :inets, :ssl, :crypto, :public_key]]
  end

  defp deps do
    [
      # Pure-Elixir JSON — no native compilation needed
      {:jason, "~> 1.4"}
    ]
  end
end
