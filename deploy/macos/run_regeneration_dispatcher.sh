#!/bin/bash
set -Eeuo pipefail
ROOT="$HOME/Penny/Applications/projectpenny"
CONFIG="$HOME/Penny/Config/review-server.env"
if [[ ! -f "$CONFIG" ]]; then
  echo "Missing review server configuration: $CONFIG" >&2
  exit 1
fi
if [[ "$(stat -f '%Lp' "$CONFIG")" != "600" ]]; then
  echo "Review server config permissions must be 600." >&2
  exit 1
fi
# shellcheck disable=SC1090
source "$CONFIG"
# The worker never needs the separate browser owner credential.
unset PENNY_REVIEW_TOKEN
: "${PENNY_REVIEW_ROOT:?Missing PENNY_REVIEW_ROOT}"
if [[ -x "$HOME/.local/bin/hermes" ]]; then
  HERMES_BIN="$HOME/.local/bin/hermes"
elif [[ -x "$HOME/.hermes/hermes-agent/.hermes/bin/hermes" ]]; then
  HERMES_BIN="$HOME/.hermes/hermes-agent/.hermes/bin/hermes"
else
  echo "Hermes CLI not found in either verified Penny installation path." >&2
  exit 1
fi
export PYTHONPATH="$ROOT${PYTHONPATH:+:$PYTHONPATH}"
exec /usr/bin/python3 -m penny_originals.dispatch_queue \
  --queue-root "$PENNY_REVIEW_ROOT" \
  --hermes-bin "$HERMES_BIN" \
  --profile penny \
  --board penny-business \
  --workspace "$HOME/Penny/Deliverables"
