"""Trusted local permit administration; never run with planner credentials."""
import argparse
import json
import logging
from uuid import UUID

from penny.business.discovery_authority import arm, revoke, status
from .config import load_config

logger=logging.getLogger(__name__)


def main(argv=None):
    logging.basicConfig(level=logging.INFO)
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config",required=True)
    commands=parser.add_subparsers(dest="command",required=True)
    commands.add_parser("status")
    grant=commands.add_parser("arm")
    grant.add_argument("--reviewer-id",type=UUID,required=True)
    grant.add_argument("--seconds",type=int,required=True)
    grant.add_argument("--confirm",action="store_true")
    remove=commands.add_parser("revoke")
    remove.add_argument("--confirm",action="store_true")
    args=parser.parse_args(argv)
    try:
        if args.command!="status" and not args.confirm:
            logger.warning("Explicit Maker confirmation required")
            return 1
        dsn=load_config(args.config,"operator").dsn
        if args.command=="arm":
            ok=arm(dsn,args.reviewer_id,seconds=args.seconds,confirmed=True)
        elif args.command=="revoke":
            ok=revoke(dsn)
        else:
            print(json.dumps(status(dsn)))
            return 0
        print(json.dumps({"accepted":ok}))
        return 0 if ok else 1
    except Exception as exc:
        logger.error("Discovery authorization command failed (%s)",type(exc).__name__)
        return 1


if __name__=="__main__":
    raise SystemExit(main())
