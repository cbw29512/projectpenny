"""Local private shop edit rehearsal; never install with operator credentials as a timer."""
import argparse
import json
import logging
from uuid import UUID

from penny.business.shop_edit_admission import request_edit
from penny.business.shop_edit_apply import apply_edit
from penny.business.shop_edit_authority import arm, revoke
from .config import load_config

logger = logging.getLogger(__name__)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--config", required=True)
    commands = p.add_subparsers(dest="action", required=True)
    for action in ("arm", "revoke", "request", "apply"):
        cmd = commands.add_parser(action)
        cmd.add_argument("identifier", type=UUID)
        cmd.add_argument("--confirm", action="store_true")
        if action == "arm":
            cmd.add_argument("--reviewer-id", type=UUID, required=True)
            cmd.add_argument("--seconds", type=int, required=True)
    a = p.parse_args(argv)
    try:
        if not a.confirm:
            raise PermissionError("explicit local confirmation required")
        dsn = load_config(a.config, "operator").dsn
        if a.action == "arm":
            result = {"accepted": arm(dsn, a.identifier, a.reviewer_id,
                                      seconds=a.seconds, confirmed=True)}
        elif a.action == "revoke":
            result = {"accepted": revoke(dsn, a.identifier, confirmed=True)}
        elif a.action == "request":
            r = request_edit(dsn, a.identifier)
            result = {"status": r.status, "work_id": str(r.task_id) if r.task_id else None,
                      "replayed": r.replayed}
        else:
            result = apply_edit(dsn, a.identifier)
        print(json.dumps(result, ensure_ascii=True, sort_keys=True))
        return 0 if result.get("accepted") is True or result.get("status") in (
            "accept", "saved_private_draft") else 1
    except Exception as exc:
        logger.error("Shop edit command refused (%s)", type(exc).__name__)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
