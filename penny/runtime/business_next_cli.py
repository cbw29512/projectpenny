"""Explicit Maker-only selection; never install as an unattended service."""
import argparse
import json
import logging
from uuid import UUID

from penny.business.continuous_selection import select_next
from .config import load_config

logger = logging.getLogger(__name__)


def main(argv=None):
    logging.basicConfig(level=logging.INFO)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True)
    parser.add_argument("--reviewer-id", type=UUID, required=True)
    parser.add_argument("--confirm", action="store_true")
    args = parser.parse_args(argv)
    try:
        if not args.confirm:
            logger.warning("Explicit Maker confirmation required")
            return 1
        cfg = load_config(args.config, "operator")
        result = select_next(cfg.dsn, reviewer_id=args.reviewer_id,
                             confirmed=True)
        print(json.dumps({"lane": result.lane, "status": result.status,
                          "task_id": str(result.task_id) if result.task_id else None,
                          "replayed": result.replayed}))
        return 0 if result.status in (
            "accept", "busy", "unfinished_business", "candidate_review_required",
            "business_draft_busy", "business_draft_quota") else 1
    except Exception as exc:
        logger.error("Private selection command failed (%s)", type(exc).__name__)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
