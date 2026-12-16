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
if [[ ! -f "$PENNY_REVIEW_ROOT/review.json" ]] && ! find "$PENNY_REVIEW_ROOT" -mindepth 2 -maxdepth 2 -type f -name review.json -print -quit | grep -q .; then
  echo "No review packages found; production queue integration is not installed." >&2
  exit 1
fi
export PYTHONPATH="$ROOT${PYTHONPATH:+:$PYTHONPATH}"
exec /usr/bin/python3 -m penny_originals.review_server --root "$PENNY_REVIEW_ROOT" --host 127.0.0.1 --port 8789
