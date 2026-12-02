"""Local Maker controls for scoped mentorship permits."""
import argparse
import logging
from pathlib import Path
from uuid import UUID

from penny.runtime.config import load_config
from .ledger import Ledger
from .permit import arm, revoke, reconcile
from .protocol import canonical, uuid_text

logger=logging.getLogger(__name__)


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root",type=Path,default=Path.home()/".config/penny-mailbox")
    parser.add_argument("--config",type=Path,default=Path.home()/".config/penny/operator.json")
    commands=parser.add_subparsers(dest="action",required=True)
    grant=commands.add_parser("arm")
    grant.add_argument("message_id")
    grant.add_argument("--sha256",required=True)
    grant.add_argument("--reviewer",type=UUID,required=True)
    grant.add_argument("--seconds",type=int,default=3600)
    grant.add_argument("--confirm",action="store_true",required=True)
    cancel=commands.add_parser("revoke")
    cancel.add_argument("message_id")
    cancel.add_argument("--confirm",action="store_true",required=True)
    receipt=commands.add_parser("reconcile")
    receipt.add_argument("message_id")
    args=parser.parse_args(argv)
    try:
        if not uuid_text(args.message_id):
            raise ValueError("invalid message UUID")
        dsn=load_config(args.config,"operator").dsn
        if args.action=="revoke":
            # Stop authorization even if the mailbox directory is unavailable.
            changed=revoke(dsn,UUID(args.message_id),confirmed=args.confirm)
            print(canonical({"revoked":changed,"message_id":args.message_id}))
            return 0 if changed else 1
        ledger=Ledger(args.root)
        with ledger.locked():
            if args.action=="arm":
                arm(dsn,ledger,args.message_id,args.sha256,args.reviewer,args.seconds,
                    confirmed=args.confirm)
                print(canonical({"status":"permit_recorded","message_id":args.message_id}))
            else:
                print(canonical(reconcile(dsn,ledger,args.message_id)))
        return 0
    except Exception as exc:
        logger.error("Mailbox permit control stopped (%s)",type(exc).__name__)
        return 1


if __name__=="__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
