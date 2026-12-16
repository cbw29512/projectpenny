"""Command-line adapter for the serialized regeneration dispatcher."""
import argparse
import json
import logging
import subprocess
from pathlib import Path

LOG = logging.getLogger(__name__)


def main(dispatch):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", required=True, type=Path)
    parser.add_argument("--hermes-bin")
    parser.add_argument("--profile", default="penny")
    parser.add_argument("--board", default="penny-business")
    parser.add_argument("--workspace", type=Path)
    parser.add_argument("--retry-failed", action="store_true", help="Explicit owner retry of a failed dispatch")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    try:
        print(json.dumps(dispatch(args.package, args.hermes_bin, args.profile,
                                  args.board, args.workspace, args.retry_failed), indent=2))
    except (OSError, ValueError, TypeError, subprocess.SubprocessError):
        LOG.exception("Penny regeneration dispatch failed")
        raise SystemExit(1)


