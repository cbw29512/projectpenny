"""One-case benchmark admission and durable outcome collection via existing worker."""
import logging
from hashlib import sha256

from penny.scheduler.storage_db import locked, expire_waiting
from penny.scheduler.admit import submit_locked
from penny.business.mentor_queue_state import permitted,valid_key,receipt,gate_open
from .mentor_competency import PHASES,cases,prompt,suite_digest
from .mentor_competency_store import record_locked

logger=logging.getLogger(__name__)
PREFIX="mentor-benchmark:"


def _plan(conn,key,reviewer,configuration):
    row=conn.execute("SELECT * FROM mentor_competency_plan WHERE assignment_id=%s",
                     (key,)).fetchone()
    return bool(row and row["reviewer_id"]==reviewer and
                row["suite_sha256"]==suite_digest() and
                row["configuration_sha256"]==configuration)


def _key(key,phase,case):
    return PREFIX+key+":"+phase+":"+case


def request_case(dsn,key,phase,case,*,reviewer_id,configuration_sha256,confirmed=False):
    """Explicit single request. Existing scheduler alone claims and runs it."""
    try:
        if (not permitted(reviewer_id,confirmed) or not valid_key(key)
                or not valid_key(configuration_sha256) or phase not in PHASES
                or case not in cases(phase)):
            return receipt("denied")
        with locked(dsn) as (conn,control,now):
            if not _plan(conn,key,reviewer_id,configuration_sha256):
                return receipt("plan_unavailable",key)
            old=conn.execute("""SELECT task_id FROM mentor_competency_task
                WHERE assignment_id=%s AND phase=%s AND case_name=%s""",
                (key,phase,case)).fetchone()
            if old:
                return receipt("queued",key,task_id=str(old["task_id"]),replayed=True)
            phases={r["phase"] for r in conn.execute(
                "SELECT phase FROM mentor_competency_phase WHERE assignment_id=%s",
                (key,)).fetchall()}
            # Never mix imported phases into a scheduler-backed run.
            for previous in phases:
                count=conn.execute("""SELECT count(*) AS n FROM mentor_competency_task
                    WHERE assignment_id=%s AND phase=%s""",(key,previous)).fetchone()["n"]
                if count!=len(cases(previous)):
                    return receipt("imported_evidence_exists",key)
            if phases!=set(PHASES[:PHASES.index(phase)]):
                return receipt("phase_out_of_order",key)
            if not gate_open(conn,control,now):
                return receipt("blocked",key)
            # Expire queued work through the existing scheduler routine before
            # testing capacity. Never reap or steal a running inference lease.
            expire_waiting(conn,now)
            if conn.execute("""SELECT 1 FROM mentor_competency_task b JOIN work_task t
                ON t.id=b.task_id WHERE t.state IN ('queued','running') LIMIT 1""").fetchone():
                return receipt("benchmark_busy",key)
            if conn.execute("""SELECT count(*) AS n FROM mentor_competency_task
                WHERE requested_at>%s""",(now-86400,)).fetchone()["n"]>=12:
                return receipt("daily_limit",key)
            text=prompt(case,phase)
            task=submit_locked(conn,control,now,None,_key(key,phase,case),text,
                               deadline_cap=now+3600)
            if task.status!="accept":
                return receipt(task.status,key)
            if task.replayed:
                raise RuntimeError("unlinked benchmark task")
            conn.execute("INSERT INTO mentor_competency_task VALUES (%s,%s,%s,%s,%s,%s)",
                (key,phase,case,task.task_id,sha256(text.encode()).hexdigest(),now))
            return receipt("queued",key,task_id=str(task.task_id),replayed=False)
    except Exception as exc:
        logger.error("Benchmark case admission failed (%s)",type(exc).__name__)
        raise


def collect(dsn,key,phase,*,reviewer_id,configuration_sha256,confirmed=False):
    """Derive scores only from exact terminal scheduler records, never supplied text."""
    try:
        if (not permitted(reviewer_id,confirmed) or not valid_key(key)
                or not valid_key(configuration_sha256) or phase not in PHASES):
            return receipt("denied")
        with locked(dsn) as (conn,_,now):
            if not _plan(conn,key,reviewer_id,configuration_sha256):
                return receipt("plan_unavailable",key)
            expire_waiting(conn,now)
            rows=conn.execute("""SELECT b.*,t.payload,t.member_id,t.idempotency_key,
                t.state,t.started_at,o.status AS outcome_status,o.result,o.compute_seconds
                FROM mentor_competency_task b JOIN work_task t ON t.id=b.task_id
                LEFT JOIN task_outcome o ON o.task_id=t.id
                WHERE b.assignment_id=%s AND b.phase=%s""",(key,phase)).fetchall()
            if {r["case_name"] for r in rows}!=set(cases(phase)):
                return receipt("phase_incomplete",key)
            records={}
            for row in rows:
                case=row["case_name"]
                text=prompt(case,phase)
                if (row["member_id"] is not None or row["payload"]!=text
                        or row["idempotency_key"]!=_key(key,phase,case)
                        or row["prompt_sha256"]!=sha256(text.encode()).hexdigest()):
                    return receipt("evidence_unavailable",key)
                if row["state"] in ("queued","running") or row["outcome_status"] is None:
                    return receipt("phase_pending",key)
                if row["state"]!=row["outcome_status"]:
                    return receipt("evidence_unavailable",key)
                seconds=row["compute_seconds"]
                if row["state"]=="succeeded" and row["started_at"] is not None and seconds>0:
                    records[case]={"output":row["result"],"elapsed_ms":seconds*1000,
                                   "status":"returned"}
                elif row["state"] in ("expired","canceled") and row["started_at"] is None and seconds==0:
                    records[case]={"output":None,"elapsed_ms":0,"status":"not_run"}
                elif row["state"] in ("failed","canceled") and seconds>0:
                    records[case]={"output":None,"elapsed_ms":seconds*1000,"status":"execution_error"}
                else:
                    return receipt("evidence_unavailable",key)
            return record_locked(conn,now,key,phase,records,reviewer_id,configuration_sha256)
    except Exception as exc:
        logger.error("Benchmark outcome collection failed (%s)",type(exc).__name__)
        raise
