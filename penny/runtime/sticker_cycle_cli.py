"""One bounded private product-controller invocation; operator rehearsal only."""
import argparse
import json
import logging
from uuid import UUID

from penny.business.sticker_cycle import tick
from .config import load_config


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True)
    parser.add_argument("--parent", required=True, type=UUID)
    parser.add_argument("--experiment", required=True, type=UUID)
    parser.add_argument("--digest", required=True)
    parser.add_argument("--reviewer-id", required=True, type=UUID)
    parser.add_argument("--confirm", action="store_true")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO)
    try:
        dsn = load_config(args.config, "operator").dsn
        outcome = tick(dsn, args.parent, args.experiment,
            expected_sha256=args.digest, reviewer_id=args.reviewer_id,
            confirmed=args.confirm)
        print(json.dumps(outcome, indent=2))
        return 0 if outcome["status"] in (
            "redesign_queued", "correction_queued", "waiting",
            "awaiting_quality_review") else 1
    except Exception as exc:
        logging.error("Private product controller stopped (%s)", type(exc).__name__)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
