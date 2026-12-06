"""Bounded, read-only department snapshots for the existing local kiosk."""
import json
import logging
import os
from pathlib import Path
import stat

logger = logging.getLogger(__name__)
ROOT = Path("/var/lib/penny-telemetry/departments")
LIMIT = 32768
RESEARCH = {"schema","run_id","state","sampled_at","started_at","assignment",
            "model","phase","tool_calls","sources","proposals"}
PROPOSAL = {"id","title","summary","source_count","status"}
ESCALATION = {"board","task_id","reason","attempted","owner_action","evidence_ref",
              "updated_at","reason_type"}

def integer(x):
    return type(x) is int and 0 <= x <= 2**53-1

def text(x, limit):
    return (type(x) is str and 0 < len(x) <= limit and bool(x.strip())
            and all(ord(c) >= 32 and ord(c) != 127 for c in x))

def exact(x, keys):
    return type(x) is dict and set(x) == keys

def nullable_count(x):
    return x is None or integer(x)

def validate(kind, row):
    if kind == "research":
        if not exact(row, RESEARCH) or row["schema"] != "penny-research-status/v1":
            raise ValueError("research schema")
        if not (integer(row["sampled_at"]) and integer(row["started_at"])
                and row["started_at"] <= row["sampled_at"]
                and row["state"] in ("running","blocked","submitted","leads_only","awaiting_evidence","failed","idle")
                and all(text(row[k], n) for k,n in (("run_id",100),("assignment",160),
                    ("model",100),("phase",160)))
                and all(nullable_count(row[k]) for k in ("tool_calls","sources"))):
            raise ValueError("research fields")
        proposals = row["proposals"]
        if proposals is not None:
            if type(proposals) is not list or len(proposals)>10:
                raise ValueError("proposal list")
            ids = set()
            for p in proposals:
                if not (exact(p, PROPOSAL) and text(p["id"],100) and text(p["title"],120)
                        and text(p["summary"],220) and nullable_count(p["source_count"])
                        and p["status"] in ("unreviewed","leads_only")
                        and p["id"] not in ids):
                    raise ValueError("proposal fields")
                ids.add(p["id"])
    elif kind == "owner_escalations":
        if not exact(row, {"schema","sampled_at","items"}) or row["schema"] != "penny-owner-escalations/v1":
            raise ValueError("escalation schema")
        if not integer(row["sampled_at"]) or type(row["items"]) is not list or len(row["items"])>50:
            raise ValueError("escalation list")
        ids = set()
        for x in row["items"]:
            if not (exact(x, ESCALATION) and integer(x["updated_at"])
                    and x["updated_at"]<=row["sampled_at"]
                    and all(text(x[k], n) for k,n in (("board",160),("task_id",160),
                        ("reason",220),("attempted",220),("owner_action",220),("evidence_ref",160)))
                    and x["reason_type"] in ("authority_required","recovery_exhausted","missing_owner_input")):
                raise ValueError("escalation fields")
            key = (x["board"],x["task_id"])
            if key in ids:
                raise ValueError("duplicate escalation")
            ids.add(key)
    else:
        raise ValueError("unknown feed")
    return row

def strict_object(pairs):
    row = {}
    for k,v in pairs:
        if k in row:
            raise ValueError("duplicate key")
        row[k] = v
    return row

def read_department(kind, root=ROOT):
    try:
        if kind not in ("research","owner_escalations"):
            raise ValueError("unknown feed")
        fd = os.open(str(root / (kind + ".json")), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd,"rb") as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_size > LIMIT or info.st_mode & 0o077:
                raise ValueError("unsafe checkpoint file")
            raw = stream.read(LIMIT+1)
        if len(raw)>LIMIT:
            raise ValueError("oversized checkpoint")
        return validate(kind,json.loads(raw,object_pairs_hook=strict_object))
    except FileNotFoundError:
        return None
    except Exception as exc:
        logger.warning("Department checkpoint rejected: %s",type(exc).__name__)
        return None

def with_department(snapshot, kind):
    # The existing scheduler and hardware snapshots remain authoritative.
    return {**snapshot, kind:read_department(kind)}
