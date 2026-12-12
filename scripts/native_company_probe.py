"""Disposable native proposal/learning path using actual gateway and native DB.

Only model conversation results are synthetic. No network or production work.
"""
from dataclasses import asdict
from hashlib import sha256
import json
import logging
import os
from pathlib import Path
from time import time
from types import SimpleNamespace

from hermes_cli import kanban_db as kb
from hermes_cli import kanban_db_connect as kbc
from gateway import session_kanban as gateway
from native_bound_probe import bind
from penny.qc.common import canonical_bytes, canonical_sha256
from penny.qc.private_record import persist_private_record
from penny.runtime.native_decision_history import DecisionLane
from penny.runtime.native_decision import reconcile_native_decision
from penny.runtime.proposal_source_review import PROPOSAL_FIELDS

logger=logging.getLogger(__name__)
QUOTE="Synthetic observed price: 5 USD"
LESSON="Synthetic lesson: prefer a small reversible experiment."


def new_card(conn,db,root,archive,*,prior=None,policy_transform=None):
    work=root/("followup-work" if prior else "initial-work")
    work.mkdir(mode=0o700)
    tid=kb.create_task(conn,title="Synthetic proposal",assignee="penny-research",
        workspace_kind="dir",workspace_path=str(work),completion_contract="local-only")
    lane=DecisionLane("penny-business",str(db),tid,str(work),"proposal-"+tid,
                      "synthetic-authority","penny-research","qc",2)
    row={"schema":"penny.native-proposal-policy/v2","lane":asdict(lane),
         "archive_root":str(archive),"max_context_bytes":20000,"max_result_bytes":10000,
         "source_review":{"sources":[{"source_id":"synthetic-source",
             "url":"https://example.org/synthetic","captured_at":int(time()),
             "sha256":sha256(QUOTE.encode()).hexdigest(),"content":QUOTE}],
             "max_source_age":3600,"max_receipt_age":60,"key_hex":"ab"*32}}
    if prior:
        row["learning_scope"]={"predecessors":[asdict(prior)],"topics":["synthetic-market"],"limit":2}
    if policy_transform is not None:
        row=policy_transform(lane,row)
    key=canonical_sha256({"board":"penny-business","task_id":tid})
    persist_private_record(root/".penny-native",key,canonical_bytes(row))
    return lane


def turn(conn,lane,*,role,output=None,expected_status,expected_assignee,expected_text=None):
    task=(kb.claim_task if role=="penny-research" else kb.claim_review_task)(
        conn,lane.task_id,ttl_seconds=300)
    if task is None or task.assignee!=role:
        raise ValueError("Native proposal claim has wrong assignee or phase")
    context=bind(conn,task,Path(lane.db))
    context["context"]="Synthetic assignment context"
    calls=[]
    def conversation(prompt,**kwargs):
        if output is None:
            raise ValueError("Unexpected local model conversation in this fixture")
        calls.append(prompt)
        if expected_text is not None and expected_text not in prompt:
            raise ValueError("Expected archived context missing from native prompt")
        return {"completed":True,"final_response":json.dumps(output)}
    result=gateway._run_task_turns(SimpleNamespace(run_conversation=conversation),
        {"text":"Synthetic assignment"},[],context)
    current=kb.get_task(conn,lane.task_id)
    if (result.get("completed") is not True or current.status!=expected_status
            or (expected_assignee is not None and current.assignee!=expected_assignee)
            or len(calls)!=(0 if output is None else 1)):
        raise ValueError("Unexpected native proposal outcome")
    return task.current_run_id


def proposal(*,correct):
    row={key:"Synthetic hypothesis and bounded experiment" for key in PROPOSAL_FIELDS}
    # The proposal remains identical: only the defective source quote changes.
    return {"proposal":row,"research_claims":[{"source_id":"synthetic-source",
        "quote":QUOTE if correct else "Fabricated synthetic quote"}]}


def run():
    root=Path.home().resolve()
    archive=root/"company-archive"
    archive.mkdir(mode=0o700)
    # The separate probe uses its own disposable HOME and native board.
    (root/".penny-native").mkdir(mode=0o700)
    db=root/"company.sqlite"
    os.environ["HERMES_KANBAN_DB"]=str(db)
    kb.init_db()
    with kbc.connect() as conn:
        lane=new_card(conn,db,root,archive)
        turn(conn,lane,role="penny-research",output=proposal(correct=False),
             expected_status="review",expected_assignee="qc")
        turn(conn,lane,role="qc",expected_status="ready",expected_assignee="penny-research")
        turn(conn,lane,role="penny-research",output=proposal(correct=True),
             expected_status="review",expected_assignee="qc",expected_text="exact-line-not-found")
        turn(conn,lane,role="qc",expected_status="review",expected_assignee="penny")
        rid=turn(conn,lane,role="penny",output={"action":"defer","topic":"synthetic-market",
            "rationale":LESSON,"next_research_question":None},expected_status="done",
            expected_assignee=None,expected_text="hypotheses_verified")
        proof=reconcile_native_decision(conn,lane,rid,archive_root=archive,now=int(time()))
        if proof["status"]!="reconciled" or proof["state"]!="deferred":
            raise ValueError("Native CEO receipt not reconciled")
        followup=new_card(conn,db,root,archive,prior=lane)
        turn(conn,followup,role="penny-research",output=proposal(correct=True),
             expected_status="review",expected_assignee="qc",expected_text=LESSON)
        print(json.dumps({"status":"passed","proposal_turns":6,"defect_rework":True,
            "independent_source_check":True,"decision_reconciled":True,"next_assignment_learning":True,
            "actual_model_inference":False,"live_containment":False}))


if __name__=="__main__":
    logging.basicConfig(level=logging.INFO)
    try:
        run()
    except Exception:
        logger.exception("Disposable native proposal probe failed")
        raise SystemExit(1)
