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
set -a
# shellcheck disable=SC1090
source "$CONFIG"
set +a
: "${PENNY_REVIEW_TOKEN:?Missing PENNY_REVIEW_TOKEN}"
: "${PENNY_REVIEW_ROOT:?Missing PENNY_REVIEW_ROOT}"
if [[ ! -d "$PENNY_REVIEW_ROOT" ]]; then
  echo "Review queue root does not exist: $PENNY_REVIEW_ROOT" >&2
  exit 1
fi
export PYTHONPATH="$ROOT${PYTHONPATH:+:$PYTHONPATH}"
exec /usr/bin/python3 -m penny_originals.review_server --root "$PENNY_REVIEW_ROOT" --host 127.0.0.1 --port 8789
