"""One isolated learning tick; no model, operator credentials or arbitrary input."""
import argparse
import logging

import psycopg
from psycopg.conninfo import conninfo_to_dict

from penny.guardian.policy import identity_matches
from .config import load_config
from .learning_planner_audit import LOGIN, verify_planner_login

logger = logging.getLogger(__name__)
NORMAL = {"accept","busy","hour_already_requested","learning_quota",
          "no_eligible_work","permit_required","resting","blocked"}


def tick(dsn):
    try:
        if not identity_matches() or conninfo_to_dict(dsn).get("user") != LOGIN:
            raise PermissionError("planner identity refused")
        with psycopg.connect(dsn,connect_timeout=5) as conn:
            conn.execute("SET LOCAL lock_timeout='5s'")
            conn.execute("SET LOCAL statement_timeout='10s'")
            if not verify_planner_login(conn):
                raise PermissionError("planner privilege audit refused")
            rows=conn.execute("SELECT * FROM public.penny_learning_plan()").fetchall()
            if len(rows)!=1:
                raise RuntimeError("unexpected planner response")
            status,task=rows[0]
            if status not in NORMAL or (status=="accept")!=(task is not None):
                raise RuntimeError("invalid planner response")
            return status,task
    except Exception as exc:
        logger.error("Learning tick refused (%s)",type(exc).__name__)
        raise


def main(argv=None):
    logging.basicConfig(level=logging.INFO)
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config",required=True)
    args=parser.parse_args(argv)
    try:
        cfg=load_config(args.config,"learning-planner")
        status,task=tick(cfg.dsn)
        logger.info("Learning planner: %s task=%s",status,task)
        return 0
    except Exception as exc:
        logger.error("Planner invocation failed (%s)",type(exc).__name__)
        return 1


if __name__=="__main__":
    raise SystemExit(main())
