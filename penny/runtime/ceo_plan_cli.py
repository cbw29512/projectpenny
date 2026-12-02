"""Local explicit CEO planning and delegation; no automatic approval."""
import argparse
import json
import logging
from uuid import UUID
from penny.business.ceo_plan import request_plan
from penny.business.ceo_dispatch import dispatch_plan
from .config import load_config

logger = logging.getLogger(__name__)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--config", required=True)
    sub = p.add_subparsers(dest="action", required=True)
    request = sub.add_parser("request")
    request.add_argument("--reviewer-id", type=UUID, required=True)
    dispatch = sub.add_parser("dispatch")
    dispatch.add_argument("plan_id", type=UUID)
    for cmd in (request, dispatch):
        cmd.add_argument("--confirm", action="store_true")
    a = p.parse_args(argv)
    try:
        if not a.confirm:
            raise PermissionError("explicit local confirmation required")
        dsn = load_config(a.config, "operator").dsn
        result = (request_plan(dsn, reviewer_id=a.reviewer_id, confirmed=True)
                  if a.action == "request" else
                  dispatch_plan(dsn, a.plan_id, confirmed=True))
        print(json.dumps({"status": result.status,
                          "work_id": str(result.task_id) if result.task_id else None,
                          "replayed": result.replayed}))
        return 0 if result.status in ("accept", "held") else 1
    except Exception as exc:
        logger.error("CEO command refused (%s)", type(exc).__name__)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
