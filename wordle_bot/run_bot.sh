#!/usr/bin/env bash
# Wordle Bot runner — sets up Elixir/Erlang PATH and launches the escript
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OTP_BIN="$HOME/.elixir_install/otp/bin"
ELIXIR_BIN="$HOME/.elixir_install/elixir/bin"

export PATH="$ELIXIR_BIN:$OTP_BIN:$PATH"

exec "$SCRIPT_DIR/wordle_bot" "$@"
