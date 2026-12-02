"""Collect exact permitted results without operator credentials or outbound I/O."""
import argparse
import logging
from pathlib import Path
from uuid import UUID

import psycopg
from psycopg.conninfo import conninfo_to_dict
from psycopg.rows import dict_row

from penny.guardian.policy import identity_matches
from penny.runtime.config import load_config
from .collector_boundary import isolated_ledger
from .draft import DraftReviewRequired, TERMINAL, WAITING, build_draft
from .protocol import assignment,digest,uuid_text,validate

logger=logging.getLogger(__name__)
MAX_INBOX=1000


def lookup(dsn,key,expected):
    try:
        if conninfo_to_dict(dsn).get("user")!="penny_mailbox_collector":
            raise PermissionError("dedicated collector role required")
        with psycopg.connect(dsn,row_factory=dict_row,connect_timeout=5) as conn:
            conn.execute("SET LOCAL statement_timeout='5s'")
            rows=conn.execute("SELECT * FROM public.penny_mailbox_collect(%s,%s)",
                              (UUID(key),expected)).fetchall()
        if len(rows)>1:
            raise ValueError("duplicate admission evidence")
        return rows[0] if rows else None
    except Exception as exc:
        logger.error("Collector database lookup refused (%s)",type(exc).__name__)
        raise


def collect_one(ledger,key,read_outcome):
    try:
        record=ledger.read("inbox",key)
        if record is None:
            raise ValueError("inbox missing")
        message=validate(record["message"])
        if not assignment(message) or message["message_id"]!=key:
            raise ValueError("invalid assignment identity")
        # Existing reviewed delivery and drafts are immutable.
        if ledger.read("draft",key) is not None:
            return "already_collected"
        expected=digest(record)
        row=read_outcome(key,expected)
        if row is None:
            return "no_permitted_task"
        task=str(row["task_id"])
        if not uuid_text(task) or row["state"] not in TERMINAL|WAITING:
            raise ValueError("invalid outcome evidence")
        if row["state"] in TERMINAL and row["status"]!=row["state"]:
            raise ValueError("inconsistent terminal evidence")
        admission={"inbox_sha256":expected,"task_id":task}
        ledger.put("admitted",key,admission)
        if row["state"] in WAITING:
            return row["state"]
        # Reuse supervised adapter's exact message IDs, failure text and format.
        try:
            build_draft(ledger,key,record,admission,row)
        except DraftReviewRequired:
            # No reply is fabricated or truncated. Keep the DB result and
            # admission receipt for local review; other assignments can proceed.
            return "content_review_required"
        return "collected"
    except Exception as exc:
        logger.error("Collector refused receipt (%s)",type(exc).__name__)
        raise


def tick(ledger,read_outcome):
    try:
        if not identity_matches():
            raise PermissionError("identity mismatch")
        counts={}
        with ledger.locked():
            paths=sorted(ledger.root.glob("inbox-*.json"))
            if len(paths)>MAX_INBOX:
                raise RuntimeError("inbox retention review required")
            for path in paths:
                key=path.stem.removeprefix("inbox-")
                if not uuid_text(key):
                    raise ValueError("invalid inbox filename")
                status=collect_one(ledger,key,read_outcome)
                counts[status]=counts.get(status,0)+1
        logger.info("Mailbox collector counts: %s",counts)
        return counts
    except Exception as exc:
        logger.error("Collector tick stopped (%s)",type(exc).__name__)
        raise


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root",type=Path,required=True,
                        help="Explicit credential-free receipt directory")
    parser.add_argument("--config",type=Path,required=True)
    args=parser.parse_args()
    try:
        ledger=isolated_ledger(args.root,args.config)
        dsn=load_config(args.config,"operator").dsn
        if conninfo_to_dict(dsn).get("user")!="penny_mailbox_collector":
            raise PermissionError("dedicated collector role required")
        tick(ledger,lambda key,expected:lookup(dsn,key,expected))
        return 0
    except Exception as exc:
        logger.error("Mailbox collection unavailable (%s)",type(exc).__name__)
        return 1


if __name__=="__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
