"""Maker-only live CEO smoke check after migration 095. No writes or model calls."""
import json
import logging
from pathlib import Path

from penny.business.ceo_brief import executive_brief
from penny.progress.ceo_daily_report import preview as daily_preview
from penny.progress.ceo_journal_read import reviewed_journal
from penny.runtime.config import load_config
from penny.scheduler.storage_db import locked

logger = logging.getLogger(__name__)
TABLES = (
    "ceo_plan_task", "ceo_plan_dispatch", "ceo_journal_review",
    "ceo_journal_withdrawal", "ceo_daily_report", "ceo_daily_withdrawal",
)


def preflight(dsn):
    """Use the actual operator login and shared scheduler lock, not SET ROLE."""
    with locked(dsn) as (conn, control, now):
        identity = conn.execute(
            "SELECT current_database() AS db,current_user AS role"
        ).fetchone()
        if identity != {"db": "penny", "role": "penny_rehearsal"}:
            raise PermissionError("unexpected operator identity")
        for table in TABLES:
            row = conn.execute(
                "SELECT to_regclass(%s) IS NOT NULL AS installed",
                ("public." + table,),
            ).fetchone()
            if not row["installed"]:
                raise RuntimeError("CEO schema not installed")
        gate = conn.execute("""SELECT enabled,uncertain,cycle_token IS NOT NULL AS busy
            FROM inference_runtime WHERE singleton""").fetchone()
        if not gate:
            raise RuntimeError("inference runtime missing")
        counts = conn.execute("SELECT state,count(*) AS n FROM work_task GROUP BY state").fetchall()
        return {"database":identity["db"], "operator":identity["role"], "as_of":now,
                "paused":control["paused"], "inference":gate,
                "task_counts":{r["state"]:r["n"] for r in counts}}


def main():
    try:
        dsn = load_config(Path.home()/".config/penny/operator.json","operator").dsn
        print(json.dumps({"preflight":preflight(dsn)},indent=2))
    except Exception as exc:
        logger.error("CEO preflight stopped (%s); verify Step 30 output",type(exc).__name__)
        return 1

    failed = False
    # Distinguish a working empty journal from missing database access.
    for name, operation in (
        ("executive_brief", executive_brief),
        ("daily_report_preview", daily_preview),
        ("reviewed_journal", reviewed_journal),
    ):
        try:
            value = operation(dsn)
            if value is None:
                raise RuntimeError("unavailable")
            print(json.dumps({name:value},indent=2,ensure_ascii=True))
            # Journal can legitimately be empty, but its query must succeed.
            if name=="reviewed_journal":
                with locked(dsn) as (conn, _, _):
                    conn.execute("""SELECT r.plan_id,w.withdrawn_at
                        FROM ceo_journal_review r LEFT JOIN ceo_journal_withdrawal w
                        ON w.plan_id=r.plan_id LIMIT 1""").fetchone()
        except Exception as exc:
            logger.error("CEO smoke check %s failed (%s)",name,type(exc).__name__)
            failed = True
    print("CEO smoke: " + ("BLOCKED" if failed else "READ PATHS VERIFIED"))
    return 1 if failed else 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
