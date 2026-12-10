"""Capture once per approved proposal; replay the same protected evidence for QC."""
from dataclasses import dataclass, field, replace
import base64
from hashlib import sha256
import logging
from pathlib import Path
from time import time

from penny.qc.bound_runtime import _claim
from penny.qc.common import canonical_bytes, canonical_sha256, digest, exact_object, integer, text
from penny.qc.ollama_transport import strict_json
from penny.qc.private_record import read_private_record, persist_private_record
from penny.runtime.native_decision_history import kernel, unique, validate_lane
from penny.runtime.proposal_source_review import parse_source_review, MAX_SOURCES
from penny.runtime.public_source_capture import capture_source, extract_text, source_url
from types import SimpleNamespace

logger = logging.getLogger(__name__)
SCHEMA="penny.proposal-source-capture/v1"
MAX_RECORD=5*1024*1024


@dataclass(frozen=True)
class CapturePlan:
    sources: tuple
    max_source_age: int
    max_receipt_age: int
    key_hex: str = field(repr=False)


def parse_plan(row):
    try:
        exact_object(row,("sources","max_source_age","max_receipt_age","key_hex"),"capture plan")
        age=integer(row["max_source_age"],"source age",30*86400)
        receipt=integer(row["max_receipt_age"],"receipt age",3600)
        digest(row["key_hex"],"receipt key")
        if not age or not receipt or type(row["sources"]) is not list or not 1<=len(row["sources"])<=MAX_SOURCES:
            raise ValueError("Missing source capture bounds")
        pairs=[]
        for item in row["sources"]:
            exact_object(item,("source_id","url"),"approved source")
            sid=text(item["source_id"],"source ID",80,r"[A-Za-z0-9_.-]+")
            source_url(item["url"])
            pairs.append((sid,item["url"]))
        if len({p[0] for p in pairs})!=len(pairs) or len({p[1] for p in pairs})!=len(pairs):
            raise ValueError("Duplicate source ID or URL")
        return CapturePlan(tuple(pairs),age,receipt,row["key_hex"])
    except Exception as exc:
        logger.warning("Source capture plan refused (%s)",type(exc).__name__)
        raise


def resolve_capture(conn,context,policy,*,clock=time,capture=capture_source,
                    preflight=None):
    """Only the authenticated initial Research run may create the archive."""
    try:
        plan=policy.capture_plan
        if plan is None:
            return policy
        lane=policy.lane
        validate_lane(conn,lane)
        phase="ready" if context["profile"]==lane.research_profile else "review"
        if context["profile"] not in (lane.research_profile,lane.qc_profile,"penny"):
            raise ValueError("Foreign capture role")
        def claim():
            _claim(conn,context,SimpleNamespace(db=lane.db,submission=lane),
                   phase=phase,profile=context["profile"])
        claim()
        key=canonical_sha256({"schema":SCHEMA,"board":lane.board,"task":lane.task_id,
                              "proposal":lane.proposal_id,"authority":lane.authority_ref})
        config={"sources":plan.sources,"max_source_age":plan.max_source_age,
                "max_receipt_age":plan.max_receipt_age}
        remote=getattr(policy,"research_route",None)
        if remote is not None:
            # A local capture from a prior policy cannot masquerade as a
            # physically remote acquisition after changing topology.
            config["research_route"]=remote.credential_sha256
        config_hash=canonical_sha256(config)
        new_capture=False
        try:
            raw=read_private_record(policy.archive_root,key,max_bytes=MAX_RECORD)
        except FileNotFoundError:
            events=kernel().list_events(conn,lane.task_id)
            current=unique([e for e in events if e.run_id==context["run_id"] and e.kind=="claimed"],
                           "capture claim")
            terminal={"review_requested","changes_requested","completed","blocked"}
            if phase!="ready" or any(e.id<current.id and e.kind in terminal for e in events):
                raise ValueError("Missing original independent capture; no replacement allowed")
            if remote is not None and capture is capture_source:
                # Resolve only after the initial claim and history checks.
                # No local fallback if the approved remote channel fails.
                from functools import partial
                from penny.runtime.research_route import capture_remote
                capture=partial(capture_remote,context,policy)
            entries=[]
            for sid,url in plan.sources:
                snapshot,media,body=capture(sid,url,clock=clock)
                entries.append({"snapshot":snapshot,"media":media,
                                "raw_sha256":sha256(body).hexdigest(),
                                "raw_base64":base64.b64encode(body).decode("ascii")})
            row={"schema":SCHEMA,"key":key,"config_sha256":config_hash,"entries":entries}
            raw=canonical_bytes(row)
            if len(raw)>MAX_RECORD:
                raise ValueError("Capture archive exceeds bound")
            new_capture=True
        row=exact_object(strict_json(raw),("schema","key","config_sha256","entries"),"source archive")
        if (row["schema"],row["key"],row["config_sha256"])!=(SCHEMA,key,config_hash) or canonical_bytes(row)!=raw:
            raise ValueError("Protected source archive identity differs")
        snapshots=[]
        for entry in row["entries"]:
            exact_object(entry,("snapshot","media","raw_sha256","raw_base64"),"captured source")
            body=base64.b64decode(entry["raw_base64"],validate=True)
            snapshot=entry["snapshot"]
            if (len(body)>128*1024 or sha256(body).hexdigest()!=entry["raw_sha256"]
                    or extract_text(body,entry["media"])!=snapshot["content"]):
                raise ValueError("Captured source transformation differs")
            snapshots.append(snapshot)
        if tuple((s["source_id"],s["url"]) for s in snapshots)!=plan.sources:
            raise ValueError("Captured source coverage differs")
        review=parse_source_review({"sources":snapshots,"max_source_age":plan.max_source_age,
            "max_receipt_age":plan.max_receipt_age,"key_hex":plan.key_hex})
        if any(not 0<=int(clock())-s.captured_at<=review.max_source_age for s in review.sources):
            raise ValueError("Original source capture stale or future")
        claim()
        # Never freeze an unusable or stale snapshot as the immutable archive.
        if new_capture:
            # The full native prompt adds assignment/history overhead later.
            # Refuse even the source-only lower bound if it cannot fit, before
            # freezing an impossible immutable capture. Never truncate evidence.
            from penny.runtime.research_prompt import structured_research_instruction
            if len(structured_research_instruction(review).encode("utf-8")) > policy.max_context_bytes:
                raise ValueError("Source instruction exceeds approved proposal prompt budget")
            # Gateway callers also check the exact native prompt, including
            # assignment, archived learning and frame text, before publication.
            resolved=replace(policy,source_review=review)
            if preflight is not None:
                preflight(resolved)
            claim()
            persist_private_record(policy.archive_root,key,raw)
            claim()
        return replace(policy,source_review=review)
    except Exception as exc:
        logger.warning("Bound source capture refused (%s)",type(exc).__name__)
        raise
