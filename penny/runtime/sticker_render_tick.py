"""One restricted artwork staging tick; no operator credentials or prompt input."""
import argparse
import logging
from uuid import UUID

import psycopg
from psycopg.conninfo import conninfo_to_dict

from penny.guardian.policy import identity_matches
from .config import load_config
from .learning_planner_audit import _verify_scoped_login

LOGIN = "penny_sticker_render_executor"
OWNER = "penny_sticker_render_owner"
ROUTINE = "public.penny_sticker_cycle_stage_artwork()"
NORMAL = {"staged_private_artwork","already_staged","blocked","permit_required","ticket_required",
          "experiment_unavailable","source_unavailable","integrity_conflict",
          "busy"}
logger = logging.getLogger(__name__)


def tick(dsn):
    try:
        if not identity_matches() or conninfo_to_dict(dsn).get("user") != LOGIN:
            raise PermissionError("executor identity refused")
        with psycopg.connect(dsn,connect_timeout=5) as conn:
            conn.execute("SET LOCAL lock_timeout='5s'")
            conn.execute("SET LOCAL statement_timeout='10s'")
            if not _verify_scoped_login(conn,LOGIN,OWNER,ROUTINE):
                raise PermissionError("executor privilege audit refused")
            rows = conn.execute("SELECT * FROM public.penny_sticker_cycle_stage_artwork()").fetchall()
            if len(rows)!=1:
                raise RuntimeError("unexpected executor response")
            status,task = rows[0]
            if (status not in NORMAL or (status in ("staged_private_artwork","already_staged"))!=(task is not None)
                    or (task is not None and (type(task) is not UUID or task.int==0))):
                raise RuntimeError("invalid executor response")
            return status,task
    except Exception as exc:
        logger.error("Sticker render tick refused (%s)",type(exc).__name__)
        raise


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config",required=True)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO)
    try:
        status,task = tick(load_config(args.config,"sticker-render-executor").dsn)
        logger.info("Sticker artwork: %s task=%s",status,task)
        return 1 if status in ("source_unavailable","integrity_conflict") else 0
    except Exception as exc:
        logger.error("Executor invocation failed (%s)",type(exc).__name__)
        return 1


if __name__=="__main__":
    raise SystemExit(main())
