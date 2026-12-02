"""Trusted local planner entry point; no website or worker credentials."""
import argparse
import json
import logging
from uuid import UUID

from penny.business.hourly import plan_hour
from .config import load_config

logger = logging.getLogger(__name__)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True)
    parser.add_argument("--reviewer-id", required=True, type=UUID)
    parser.add_argument("--confirm", action="store_true")
    args = parser.parse_args(argv)
    try:
        # Refuse before opening credentials unless the operator opted in.
        if not args.confirm or args.reviewer_id.int == 0:
            logger.warning("Planner requires explicit operator confirmation")
            return 1
        config = load_config(args.config, "operator")
        result = plan_hour(config.dsn, reviewer_id=args.reviewer_id, confirmed=True)
        # Allowlist only durable planner metadata; UUIDs must serialize safely.
        output = {key: result[key] for key in (
            "outcome", "replayed", "hour_slot", "recorded_at",
            "opportunity_id", "task_id") if key in result}
        for key in ("opportunity_id", "task_id"):
            if isinstance(output.get(key), UUID):
                output[key] = str(output[key])
        print(json.dumps(output, sort_keys=True))
        return 1 if result["outcome"] in ("denied", "blocked", "admission_refused") else 0
    except Exception as exc:
        logger.error("Local planner failed (%s)", type(exc).__name__)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
