"""Local operator CLI. Polling is read-only; admission/delivery need exact review."""
import argparse
import logging
from pathlib import Path

from .ledger import Ledger
from .protocol import canonical, digest

logger = logging.getLogger(__name__)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root",type=Path,default=Path.home()/".config/penny-mailbox")
    parser.add_argument("--config",type=Path,default=Path.home()/".config/penny/operator.json")
    commands = parser.add_subparsers(dest="action",required=True)
    commands.add_parser("poll")
    commands.add_parser("queue")
    for name in ("show","admit","collect","send"):
        sub = commands.add_parser(name)
        sub.add_argument("id")
        if name in ("admit","send"):
            sub.add_argument("--sha256",required=True)
            sub.add_argument("--confirm",action="store_true",required=True)
        if name=="show":
            sub.add_argument("--draft",action="store_true")
    args = parser.parse_args(argv)
    try:
        ledger = Ledger(args.root)
        with ledger.locked():
            if args.action=="poll":
                from .github import GitHub
                count = 0
                new = 0
                for record in GitHub(ledger.root).poll():
                    key = record["message"]["message_id"]
                    previous = ledger.read("inbox",key)
                    ledger.put("inbox",key,record)
                    if previous is None:
                        new += 1
                        print(canonical({"id":key,"sha256":digest(record)}))
                    count += 1
                logger.info("Validated assignments: %s; new: %s",count,new)
            elif args.action=="queue":
                from .status import queue
                for record in queue(ledger):
                    print(canonical(record))
            elif args.action=="show":
                record = ledger.read("draft" if args.draft else "inbox",args.id)
                if record is None:
                    raise ValueError("receipt unavailable")
                print(canonical({"sha256":digest(record),"record":record}))
            elif args.action=="admit":
                from .operator import admit
                print(canonical(admit(ledger,args.id,args.sha256,args.config)))
            elif args.action=="collect":
                from .operator import collect
                record = collect(ledger,args.id,args.config)
                print(canonical({"sha256":digest(record),"record":record}))
            else:
                from .github import GitHub
                record = ledger.read("draft",args.id)
                if record is None or digest(record)!=args.sha256:
                    raise PermissionError("exact reviewed draft digest required")
                print(canonical({"comment_id":GitHub(ledger.root).deliver(ledger,args.id,record)}))
        return 0
    except Exception as exc:
        logger.error("Mailbox operation stopped (%s)",type(exc).__name__)
        return 1


if __name__=="__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
