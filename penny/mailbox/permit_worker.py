"""No-argument admission tick using a dedicated EXECUTE-only database role."""
import argparse
import logging
from pathlib import Path

import psycopg
from psycopg.conninfo import conninfo_to_dict

from penny.guardian.policy import identity_matches
from penny.runtime.config import load_config

logger = logging.getLogger(__name__)
STATUSES={"blocked","resting","busy","hourly_quota","daily_quota",
          "permit_required","existing_task_review","accept"}


def tick(dsn):
    try:
        if not identity_matches():
            raise PermissionError("identity mismatch")
        if conninfo_to_dict(dsn).get("user")!="penny_mailbox_planner":
            raise PermissionError("dedicated mailbox role required")
        with psycopg.connect(dsn,connect_timeout=5) as conn:
            conn.execute("SET LOCAL lock_timeout='5s'")
            conn.execute("SET LOCAL statement_timeout='10s'")
            rows=conn.execute("SELECT status,task_id FROM public.penny_mailbox_plan()").fetchall()
            if len(rows)!=1 or rows[0][0] not in STATUSES:
                raise ValueError("invalid admission result")
            status,task=rows[0]
            if (status=="accept")!=(task is not None):
                raise ValueError("invalid task receipt")
        logger.info("Mailbox planner: %s",status)
        return status
    except Exception as exc:
        logger.error("Mailbox planner stopped (%s)",type(exc).__name__)
        raise


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config",type=Path,required=True)
    args=parser.parse_args()
    try:
        tick(load_config(args.config,"operator").dsn)
        return 0
    except Exception as exc:
        logger.error("Mailbox planner unavailable (%s)",type(exc).__name__)
        return 1


if __name__=="__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
