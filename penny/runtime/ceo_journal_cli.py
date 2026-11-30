"""Trusted local CEO journal review; never deploys or publishes a snapshot."""
import argparse
import json
import logging
from uuid import UUID

from penny.progress.ceo_journal_review import preview, review, withdraw
from penny.progress.ceo_journal_read import reviewed_journal
from .config import load_config
from .private_evidence import read_private_file

logger = logging.getLogger(__name__)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--config", required=True)
    sub = p.add_subparsers(dest="action", required=True)
    sub.add_parser("snapshot")
    for name in ("preview", "review", "withdraw"):
        cmd = sub.add_parser(name)
        cmd.add_argument("plan_id", type=UUID)
        if name != "preview":
            cmd.add_argument("--reviewer-id", type=UUID, required=True)
            cmd.add_argument("--confirm", action="store_true")
        if name == "review":
            cmd.add_argument("--digest", required=True)
            cmd.add_argument("--summary-file", required=True)
    a = p.parse_args(argv)
    try:
        dsn = load_config(a.config, "operator").dsn
        if a.action == "snapshot":
            result = reviewed_journal(dsn)
        elif a.action == "preview":
            result = preview(dsn, a.plan_id)
        elif a.action == "review":
            if not a.confirm:
                raise PermissionError("explicit review required")
            text = read_private_file(a.summary_file, 301).decode("ascii").removesuffix("\n")
            result = {"accepted": review(dsn, a.plan_id, expected_digest=a.digest,
                summary=text, reviewer_id=a.reviewer_id, confirmed=True)}
        else:
            result = {"accepted": withdraw(dsn, a.plan_id,
                reviewer_id=a.reviewer_id, confirmed=a.confirm)}
        if result is None:
            raise PermissionError("journal source unavailable")
        print(json.dumps(result, ensure_ascii=True, indent=2))
        return 1 if result.get("accepted") is False else 0
    except Exception as exc:
        logger.error("CEO journal command refused (%s)", type(exc).__name__)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
