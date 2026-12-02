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
    parser.add_argument("--transport-root",type=Path,
                        help="Private GitHub credentials directory; defaults to legacy root for manual use")
    parser.add_argument("--config",type=Path,default=Path.home()/".config/penny/operator.json")
    commands = parser.add_subparsers(dest="action",required=True)
    poll = commands.add_parser("poll")
    poll.add_argument("--display-output", type=Path,
                      help="Refresh existing private kiosk projection from this same scan")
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
        transport_root = args.transport_root if args.transport_root is not None else ledger.root
        with ledger.locked():
            if args.action=="poll":
                from .github import GitHub
                client = GitHub(transport_root)
                candidates = client.scan() if args.display_output is not None else None
                records = client.assignments(candidates) if candidates is not None else client.poll()
                count = 0
                for record in records:
                    key = record["message"]["message_id"]
                    ledger.put("inbox",key,record)
                    print(canonical({"id":key,"sha256":digest(record)}))
                    count += 1
                logger.info("Validated assignments: %s",count)
                if candidates is not None:
                    # Publish only after all immutable inbox writes succeeded.
                    from .display import project_scan, publish
                    publish(args.display_output, project_scan(client, ledger, candidates))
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
                print(canonical({"comment_id":GitHub(transport_root).deliver(ledger,args.id,record)}))
        return 0
    except Exception as exc:
        logger.error("Mailbox operation stopped (%s)",type(exc).__name__)
        return 1


if __name__=="__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
