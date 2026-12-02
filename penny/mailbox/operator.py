"""Local-only scheduler admission and draft collection; no GitHub connection."""
from uuid import UUID

import psycopg
from psycopg.rows import dict_row
from penny.guardian.policy import identity_matches
from penny.runtime.config import load_config
from penny.scheduler.admit import submit_locked
from penny.scheduler.storage_db import locked

from .protocol import assignment, digest, validate
from .draft import build_draft


def approved(record, expected):
    if record is None or digest(record) != expected:
        raise PermissionError("exact local review digest required")
    return record


def admit(ledger, key, expected, config_path):
    record = approved(ledger.read("inbox",key),expected)
    message = validate(record["message"])
    if not assignment(message) or message["message_id"] != key or not identity_matches():
        raise PermissionError("assignment or identity refused")
    config = load_config(config_path,"operator")
    with locked(config.dsn) as (conn,control,now):
        gate = conn.execute("SELECT enabled,uncertain FROM inference_runtime WHERE singleton").fetchone()
        if control["paused"] or not gate or not gate["enabled"] or gate["uncertain"]:
            raise PermissionError("inference gate closed")
        # Existing scheduler owns quotas, task identity, lease and outcome.
        receipt = submit_locked(conn,control,now,None,"mailbox:"+key,message["body"],
                                deadline_cap=now+3600)
        if receipt.status != "accept" or receipt.task_id is None:
            raise RuntimeError("scheduler refused admission")
    # Commit precedes file receipt. Exact replay recovers a lost local receipt.
    value = {"inbox_sha256":expected,"task_id":str(receipt.task_id)}
    ledger.put("admitted",key,value)
    return value


def collect(ledger,key,config_path):
    admission = ledger.read("admitted",key)
    record = ledger.read("inbox",key)
    if admission is None or record is None or digest(record)!=admission["inbox_sha256"]:
        raise PermissionError("admission receipt unavailable")
    config = load_config(config_path,"operator")
    with psycopg.connect(config.dsn,row_factory=dict_row,connect_timeout=5) as conn:
        conn.execute("SET LOCAL statement_timeout='5s'")
        row = conn.execute("""SELECT t.state,t.payload,t.idempotency_key,o.status,o.result,
            o.compute_seconds FROM work_task t LEFT JOIN task_outcome o ON o.task_id=t.id
            WHERE t.id=%s AND t.member_id IS NULL""",(UUID(admission["task_id"]),)).fetchone()
    if (not row or row["payload"]!=record["message"]["body"]
            or row["idempotency_key"]!="mailbox:"+key):
        raise ValueError("scheduler evidence mismatch")
    return build_draft(ledger,key,record,admission,row)


