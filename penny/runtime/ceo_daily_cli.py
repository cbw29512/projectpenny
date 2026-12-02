"""Local daily CEO report review; no public deployment or automatic inference."""
import argparse
import json
import logging
from uuid import UUID

from penny.progress.ceo_daily_report import preview, review, withdraw, browser_candidate
from .config import load_config

logger = logging.getLogger(__name__)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--config", required=True)
    sub = p.add_subparsers(dest="action", required=True)
    sub.add_parser("preview")
    sub.add_parser("snapshot")
    for name in ("review","withdraw"):
        cmd = sub.add_parser(name)
        cmd.add_argument("--reviewer-id",type=UUID,required=True)
        cmd.add_argument("--confirm",action="store_true")
        if name=="review":
            cmd.add_argument("--digest",required=True)
    a=p.parse_args(argv)
    try:
        dsn=load_config(a.config,"operator").dsn
        if a.action=="preview":
            result=preview(dsn)
        elif a.action=="snapshot":
            result=browser_candidate(dsn)
        elif a.action=="review":
            result={"accepted":review(dsn,expected_digest=a.digest,
                reviewer_id=a.reviewer_id,confirmed=a.confirm)}
        else:
            result={"accepted":withdraw(dsn,reviewer_id=a.reviewer_id,confirmed=a.confirm)}
        if result is None:
            raise PermissionError("daily report unavailable")
        print(json.dumps(result,ensure_ascii=True,indent=2))
        return 1 if result.get("accepted") is False else 0
    except Exception as exc:
        logger.error("Daily CEO report command refused (%s)",type(exc).__name__)
        return 1


if __name__=="__main__":
    raise SystemExit(main())
