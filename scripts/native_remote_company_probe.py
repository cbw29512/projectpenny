"""Disposable native Research/QC/CEO integration; all external IO is synthetic.

Reuse native company fixtures and the real canonical request/response handlers.
No real credentials, network calls, model inference or live board changes.
"""
from dataclasses import asdict
from functools import partial
from hashlib import sha256
from io import BytesIO
import json
import logging
import os
from pathlib import Path
from time import time
from unittest.mock import patch

from hermes_cli import kanban_db as kb
from hermes_cli import kanban_db_connect as kbc
from native_company_probe import new_card, turn, proposal, QUOTE, LESSON
from penny.qc.adapter_config import AdapterConfig
from penny.qc.common import canonical_bytes
from penny.qc.private_record import persist_private_record
from penny.runtime.native_decision import reconcile_native_decision
from penny.runtime.research_capture import capture_frame
from penny.runtime.research_inference import ResearchInference, proposal_schema
from penny.runtime.research_route import route_key, SCHEMA
from penny.runtime.research_ssh import ResearchLink, command
from penny.runtime.research_target import serve_once

logger = logging.getLogger(__name__)
PAIR = ("synthetic-source", "https://example.org/synthetic")
CONFIG = AdapterConfig("synthetic-research", "a"*64, 65536, "low",
                       20000, 4096, 2097152, 300)


class RemoteFixture:
    def __init__(self, root):
        self.root = root/".penny-research-link"
        self.root.mkdir(mode=0o700)
        for name in ("identity", "known_hosts"):
            path = self.root/name
            path.write_text("synthetic fixture, not an SSH credential")
            path.chmod(0o600)
        self.link = ResearchLink("192.0.2.1", str(self.root/"identity"),
                                 str(self.root/"known_hosts"))
        self.capture_count = 0
        self.prompts = []
        self.executor = ResearchInference(CONFIG, transport=self.model)

    def policy(self, lane, row):
        """Bind only a disposable native card to the fixture transport."""
        raw = canonical_bytes({"schema":SCHEMA,"task_id":lane.task_id,
                               "model":asdict(CONFIG),"link":asdict(self.link)})
        persist_private_record(self.root, route_key(lane.task_id), raw)
        old = row.pop("source_review")
        row.update(schema="penny.native-proposal-policy/v3",
                   capture_plan={"sources":[{"source_id":PAIR[0],"url":PAIR[1]}],
                       "max_source_age":old["max_source_age"],
                       "max_receipt_age":old["max_receipt_age"],"key_hex":old["key_hex"]},
                   research_route={"credential_sha256":sha256(raw).hexdigest()})
        return row

    def capture(self, sid, url):
        if (sid,url) != PAIR:
            raise ValueError("Unexpected fixture source")
        self.capture_count += 1
        body = QUOTE.encode("utf-8")
        return {"source_id":sid,"url":url,"captured_at":int(time()),
                "sha256":sha256(body).hexdigest(),"content":QUOTE}, "text/plain", body

    def model(self, path, payload, **kwargs):
        if path == "/api/ps":
            return {"models":[{"name":CONFIG.model,"digest":CONFIG.model_digest,
                               "context_length":CONFIG.context}]}
        if (path != "/api/chat" or payload["format"] != proposal_schema()
                or payload["think"] != "low" or "tools" in payload):
            raise ValueError("Unexpected Research model contract")
        prompt = payload["messages"][0]["content"]
        if QUOTE not in prompt:
            raise ValueError("Captured source missing from native prompt")
        self.prompts.append(prompt)
        output = proposal(correct=len(self.prompts)>1)
        return {"model":CONFIG.model,"done":True,"done_reason":"stop",
                "prompt_eval_count":100,"eval_count":50,
                "message":{"role":"assistant","content":json.dumps(output)}}

    def pipe(self, argv, raw, *, max_response_bytes, timeout):
        if argv != command(self.link) or not 0 < timeout <= 315:
            raise ValueError("Unexpected fixture channel")
        output = BytesIO()
        with patch("penny.runtime.research_target.capture_frame",
                   partial(capture_frame,capture=self.capture)):
            serve_once(self.executor, BytesIO(raw), output,
                       allowed_sources=frozenset({PAIR}))
        reply = output.getvalue()
        if not 0 < len(reply) <= max_response_bytes:
            raise ValueError("Fixture response exceeds budget")
        return reply


def run():
    root = Path.home().resolve()
    hermes = Path(os.environ["HERMES_HOME"]).resolve()
    # The existing qualification runner allocates both empty directories.
    if (root.name!="remote-company-home" or hermes.name!="remote-company-hermes"
            or root.parent!=hermes.parent or any(root.iterdir()) or any(hermes.iterdir())
            or Path(os.environ["HERMES_KANBAN_HOME"]).resolve()!=hermes):
        raise ValueError("Fresh disposable qualification directories required")
    archive = root/"company-archive"
    archive.mkdir(mode=0o700)
    (root/".penny-native").mkdir(mode=0o700)
    fixture = RemoteFixture(root)
    db = root/"company.sqlite"
    os.environ["HERMES_KANBAN_DB"] = str(db)
    kb.init_db()
    with kbc.connect() as conn, patch("penny.runtime.research_ssh.exchange_pipe",
                                     side_effect=fixture.pipe):
        lane = new_card(conn,db,root,archive,policy_transform=fixture.policy)
        turn(conn,lane,role="penny-research",expected_status="review",expected_assignee="qc")
        turn(conn,lane,role="qc",expected_status="ready",expected_assignee="penny-research")
        turn(conn,lane,role="penny-research",expected_status="review",expected_assignee="qc")
        turn(conn,lane,role="qc",expected_status="review",expected_assignee="penny")
        if fixture.capture_count!=1 or "exact-line-not-found" not in fixture.prompts[1]:
            raise ValueError("Correction did not reuse captured evidence and QC feedback")
        rid = turn(conn,lane,role="penny",output={"action":"defer",
            "topic":"synthetic-market","rationale":LESSON,"next_research_question":None},
            expected_status="done",expected_assignee=None,expected_text="hypotheses_verified")
        proof = reconcile_native_decision(conn,lane,rid,archive_root=archive,now=int(time()))
        if proof["status"]!="reconciled" or proof["state"]!="deferred":
            raise ValueError("Missing reconciled CEO decision")
        followup = new_card(conn,db,root,archive,prior=lane,policy_transform=fixture.policy)
        turn(conn,followup,role="penny-research",expected_status="review",expected_assignee="qc")
        if fixture.capture_count!=2 or len(fixture.prompts)!=3 or LESSON not in fixture.prompts[-1]:
            raise ValueError("Follow-up did not receive prior decision")
    print(json.dumps({"status":"passed","native_turns":6,"capture_count":2,
        "remote_model_calls":3,"defect_rework":True,"decision_learning":True,
        "actual_network":False,"actual_model_inference":False,
        "production_authorized":False}))


if __name__=="__main__":
    logging.basicConfig(level=logging.INFO)
    try:
        run()
    except Exception:
        logger.exception("Disposable remote company probe failed")
        raise SystemExit(1)
