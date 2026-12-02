"""Trusted local competency evidence intake; not a live model runner."""
from hashlib import sha256
import logging

from penny.scheduler.storage_db import locked
from penny.memory.evidence import fingerprint
from penny.business.mentor_queue_state import permitted,valid_key,lookup,receipt
from penny.business.mentor_wire import canonical
from .mentor_competency import PHASES, suite_digest, score, compare

logger=logging.getLogger(__name__)


def register(dsn,key,*,reviewer_id,configuration_sha256,manifest,confirmed=False):
    """Freeze reviewed external execution conditions before recording any phase."""
    try:
        if (not permitted(reviewer_id,confirmed) or not valid_key(key)
                or not valid_key(configuration_sha256)):
            return receipt("denied")
        with locked(dsn) as (conn,_,now):
            source=lookup(conn,key,reviewer_id)
            trial=conn.execute("SELECT * FROM mentor_lesson_trial WHERE assignment_id=%s",
                               (key,)).fetchone()
            if not source or source["phase"]!="completed" or not trial or trial["reviewer_id"]!=reviewer_id:
                return receipt("trial_unavailable",key)
            mark=fingerprint(source["failed_task_id"],manifest)
            values=(suite_digest(),configuration_sha256,reviewer_id,mark.digest)
            old=conn.execute("SELECT * FROM mentor_competency_plan WHERE assignment_id=%s",
                             (key,)).fetchone()
            if old:
                actual=tuple(old[k] for k in ("suite_sha256","configuration_sha256",
                                             "reviewer_id","manifest_sha256"))
                return receipt("registered" if actual==values else "plan_conflict",key,replayed=True)
            conn.execute("INSERT INTO mentor_competency_plan VALUES (%s,%s,%s,%s,%s,%s)",
                         (key,*values,now))
            return receipt("registered",key,replayed=False)
    except Exception as exc:
        logger.error("Competency registration failed (%s)",type(exc).__name__)
        raise


def record(dsn,key,phase,records,*,reviewer_id,configuration_sha256,confirmed=False):
    """Score exact case outputs; never trust a supplied pass count or claim causality."""
    try:
        if (not permitted(reviewer_id,confirmed) or not valid_key(key)
                or not valid_key(configuration_sha256) or phase not in PHASES):
            return receipt("denied")
        with locked(dsn) as (conn,_,now):
            if conn.execute("SELECT 1 FROM mentor_competency_task WHERE assignment_id=%s LIMIT 1",
                            (key,)).fetchone():
                return receipt("scheduled_evidence_required",key)
            return record_locked(conn,now,key,phase,records,reviewer_id,configuration_sha256)
    except Exception as exc:
        logger.error("Competency recording failed (%s)",type(exc).__name__)
        raise


def record_locked(conn,now,key,phase,records,reviewer_id,configuration_sha256):
    """Shared trusted persistence; caller holds scheduler lock."""
    metrics=score(phase,records)
    digest=sha256(canonical({"phase":phase,"configuration":configuration_sha256,
                             "suite":suite_digest(),"records":records})).hexdigest()
    plan=conn.execute("SELECT * FROM mentor_competency_plan WHERE assignment_id=%s",
                      (key,)).fetchone()
    if (not plan or plan["reviewer_id"]!=reviewer_id
            or plan["configuration_sha256"]!=configuration_sha256
            or plan["suite_sha256"]!=suite_digest()):
        return receipt("plan_unavailable",key)
    rows=conn.execute("SELECT * FROM mentor_competency_phase WHERE assignment_id=%s",
                      (key,)).fetchall()
    previous={r["phase"]:r for r in rows}
    if phase in previous:
        return receipt("recorded" if previous[phase]["evidence_sha256"]==digest else
                       "evidence_conflict",key,replayed=True)
    if set(previous)!=set(PHASES[:PHASES.index(phase)]):
        return receipt("phase_out_of_order",key)
    from psycopg.types.json import Jsonb
    conn.execute("INSERT INTO mentor_competency_phase VALUES (%s,%s,%s,%s,%s)",
                 (key,phase,digest,Jsonb(metrics),now))
    return receipt("recorded",key,replayed=False,memory_approved=False)


def report(dsn,key,*,reviewer_id):
    """Return only aggregate scored evidence, never raw output or memory authority."""
    try:
        if not permitted(reviewer_id,True) or not valid_key(key):
            return None
        with locked(dsn) as (conn,_,now):
            return report_locked(conn,key,reviewer_id)
    except Exception as exc:
        logger.error("Competency report failed (%s)",type(exc).__name__)
        raise


def report_locked(conn,key,reviewer_id):
    """Read the exact immutable report inside the caller's scheduler transaction."""
    plan=conn.execute("SELECT * FROM mentor_competency_plan WHERE assignment_id=%s",
                      (key,)).fetchone()
    if not plan or plan["reviewer_id"]!=reviewer_id or plan["suite_sha256"]!=suite_digest():
        return None
    rows=conn.execute("SELECT * FROM mentor_competency_phase WHERE assignment_id=%s",
                      (key,)).fetchall()
    phases={r["phase"]:r["metrics"] for r in rows}
    if set(phases)!=set(PHASES):
        return {"status":"incomplete","recorded_phases":[p for p in PHASES if p in phases]}
    scheduled=conn.execute("SELECT count(*) AS n FROM mentor_competency_task WHERE assignment_id=%s",
                           (key,)).fetchone()["n"]
    return {"status":"scored","assignment_id":key,"suite_sha256":plan["suite_sha256"],
        "evidence_source":"scheduler_outcomes" if scheduled==12 else "reviewed_import",
        "timing_resolution_ms":1000 if scheduled==12 else None,
        "model_configuration_independently_verified":False,
        "configuration_sha256":plan["configuration_sha256"],
        "manifest_sha256":plan["manifest_sha256"],
        "phase_evidence":{r["phase"]:r["evidence_sha256"] for r in rows},
        "execution_independently_verified":False,
        **compare(*(phases[p] for p in PHASES))}
