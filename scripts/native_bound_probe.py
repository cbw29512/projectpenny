"""Disposable real Hermes DB and patched worker handlers; no live inference."""
from dataclasses import asdict
from hashlib import sha256
import base64
import json
import logging
import os
import sqlite3
from contextlib import closing
from unittest.mock import patch
from pathlib import Path
from types import SimpleNamespace

from hermes_cli import kanban_db as kb
from hermes_cli import kanban_db_connect as kbc
from tools import kanban_tools as kt
from gateway import session_kanban as gateway
from penny.qc.common import ValidationLimits, canonical_sha256, canonical_bytes
from penny.qc.adapter_config import AdapterConfig
from penny.qc.private_record import persist_private_record
from penny.qc.p01_native_check import CHECK_ID, CANDIDATE
from penny.qc.p01_edition import EDITION_CHECK_ID
from penny.qc.p01_scripture_check import EDITION
from penny.qc.review_recovery import reconcile_review
from penny.qc.bound_runtime_policy import load_policy
from penny.qc.bound_submission import reconcile_submission
from penny.qc.submission_archive import load_submission
from penny.qc.macbook_admission import worker_slot, MacBookSlotBusy
from hermes_cli import kanban_db_dispatch as dispatcher
from test_qc_p01_scripture_check import P01Tests, raw

logger = logging.getLogger(__name__)


def bind(conn, task, db):
    """Create the synthetic gateway PID binding in the disposable board."""
    context = {"board":"penny-business", "db":str(db), "task_id":task.id,
        "run_id":task.current_run_id, "claim_lock":task.claim_lock,
        "workspace":task.workspace_path, "profile":task.assignee}
    with kb.write_txn(conn):
        kb._append_event(conn, task.id, "worker_bound",
            {"pid":os.getpid(), "claim_lock":task.claim_lock}, run_id=task.current_run_id)
    os.environ.update(HERMES_KANBAN_BOARD=context["board"],
        HERMES_KANBAN_DB=context["db"], HERMES_KANBAN_TASK=task.id,
        HERMES_KANBAN_RUN_ID=str(task.current_run_id),
        HERMES_KANBAN_CLAIM_LOCK=task.claim_lock,
        HERMES_KANBAN_WORKSPACE=task.workspace_path, HERMES_PROFILE=task.assignee)
    return context


def verify_dispatch_admission():
    """Run the patched native lane selector on disposable in-memory rows."""
    with closing(sqlite3.connect(":memory:")) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute("CREATE TABLE tasks (id TEXT, assignee TEXT, status TEXT, "
                     "claim_lock TEXT, priority INTEGER, created_at INTEGER)")
        conn.executemany("INSERT INTO tasks VALUES (?,?,?,NULL,?,1)", [
            ("producer", "penny", "ready", 10),
            ("research", "penny-research", "ready", 5),
            ("review", "qc", "review", 1)])
        with patch.object(dispatcher, "_run_reclaim_phase"), \
             patch.object(dispatcher, "_tick_spawn_budget", return_value=(True, None)), \
             patch.object(dispatcher, "review_dispatch_enabled", return_value=True), \
             patch.object(dispatcher, "_profile_exists_fn", return_value=lambda name: True), \
             patch.object(dispatcher, "check_respawn_guard", return_value=None):
            def select():
                return dispatcher._dispatch_once_locked(conn, board="penny-business", dry_run=True)
            result = select()
            assert {row[0] for row in result.spawned} == {"research", "review"}, result
            assert ("producer", "penny") in result.skipped_shared_macbook
            conn.execute("UPDATE tasks SET status='running' WHERE id='producer'")
            assert {row[0] for row in select().spawned} == {"research"}
            conn.execute("UPDATE tasks SET status='ready' WHERE id='producer'")
            with worker_slot("penny"):
                assert {row[0] for row in select().spawned} == {"research"}
            assert {row[0] for row in select().spawned} == {"research", "review"}


def run():
    root = Path.home().resolve()
    source_root = Path(__file__).resolve().parent
    for module in (kb, kbc, kt, gateway):
        assert Path(module.__file__).resolve().is_relative_to(source_root)
    work, archive, logs, receipts, good, policy_root = [
        root / p for p in ("workspace","archive","logs","receipts","good",".penny-native")]
    for path in (work, archive, logs, receipts, good, policy_root):
        path.mkdir(mode=0o700)
    verify_dispatch_admission()
    fixture = P01Tests()
    fixture.setUp()
    approved_source = b"synthetic source"
    source_sha = sha256(approved_source).hexdigest()
    fixture.chapter["source"]["sha256"] = source_sha
    candidate = work / CANDIDATE
    candidate.parent.mkdir()
    fixture.chapter["verses"][2]["text"] = "Changed verse."
    candidate.write_bytes(raw(fixture.chapter))
    db = root / "probe.sqlite"
    os.environ["HERMES_KANBAN_DB"] = str(db)
    kb.init_db()
    with kbc.connect() as conn:
        tid = kb.create_task(conn, title="Synthetic native review probe", assignee="penny",
            workspace_kind="dir", workspace_path=str(work), completion_contract="local-only")
        # Synthetic narrow contract ONLY. Never copy this policy to a live card.
        limits = ValidationLimits(65536, 8, 32768, 65536, 8, 8, 16, 16, 4, 4000, 256)
        cfg = AdapterConfig("synthetic", "c"*64, 8192, True, 20000, 2048, 20000, 30)
        # Synthetic key deliberately generated from fixture text, never a live owner key.
        key_bytes = canonical_bytes({"schema":"penny.p01-owner-key/v1", "edition":EDITION,
            "book":"Genesis", "chapter":1, "original_source_sha256":sha256(b"synthetic key").hexdigest(),
            "verses":[{"verse":n,"sha256":sha256(f"Synthetic text {n}.".encode()).hexdigest()}
                      for n in range(1,32)]})
        row = {"schema":"penny.native-policy/v1", "board":"penny-business", "task_id":tid,
            "db":str(db), "submission":{"board":"penny-business", "producer_profile":"penny",
                "reviewer_profile":"qc", "workspace":str(work), "archive_root":str(archive),
                "approved_paths":[CANDIDATE], "contract_id":"synthetic-probe",
                "contract_version":"1", "criteria":[["exact","Exact synthetic text"]]},
            "review":{"board":"penny-business","reviewer_profile":"qc","worker_id":"qc",
                      "correction_limit":1,"good_workspace":None},
            "limits":asdict(limits), "review_policy":{"required_check_ids":[CHECK_ID, EDITION_CHECK_ID],
                "semantic_map":{}, "execution_map":{"exact":[CHECK_ID, EDITION_CHECK_ID]},
                "model":asdict(cfg), "principal":"synthetic-independent-runner"},
            "reference":{"source":base64.b64encode(approved_source).decode(),
                "source_sha256":source_sha,"comparison":base64.b64encode(fixture.ref).decode(),
                "comparison_sha256":fixture.ref_digest,
                "owner_key":base64.b64encode(key_bytes).decode(),
                "owner_key_sha256":sha256(key_bytes).hexdigest()},
            "artifact_kinds":{CANDIDATE:"build-output"}, "log_root":str(logs),
            "receipt_root":str(receipts), "good_root":str(good)}
        key = canonical_sha256({"board":"penny-business","task_id":tid})
        persist_private_record(policy_root, key, canonical_bytes(row))
        policy = load_policy(tid)
        # Two actual native producer/reviewer cycles: defect then correction.
        for fail in (True, False):
            task = kb.claim_task(conn, tid, ttl_seconds=300)
            assert task is not None
            context = bind(conn, task, db)
            assert kt.owned_kanban_task() == tid, "Synthetic worker ownership missing"
            refused = json.loads(kt._handle_complete({"summary":"fake pass"}))
            assert "Independent QC completion is required" in refused.get("error", ""), refused
            refused = json.loads(kt._handle_request_changes({"reason":"fake correction"}))
            assert "Independent QC correction must use" in refused.get("error", ""), refused
            current = kb.get_task(conn, tid)
            assert current.status == "running" and current.current_run_id == task.current_run_id
            submitted = json.loads(kt._handle_request_review({
                "summary":"synthetic handoff","reviewer":"penny",
                "metadata":{"penny_review_request_sha256":"0"*64}}))
            assert submitted.get("ok"), submitted
            assert kb.get_task(conn, tid).assignee == "qc"
            producer_run = next(r for r in kb.list_runs(conn, tid) if r.id == task.current_run_id)
            request_hash = producer_run.metadata["penny_review_request_sha256"]
            archived, _ = load_submission(archive, request_hash, limits=limits,
                                         now=int(__import__("time").time()))
            recovered_submission = reconcile_submission(conn, archived, lane=policy.submission,
                producer_run_id=task.current_run_id, claim_lock=context["claim_lock"],
                limits=limits, now=int(__import__("time").time()))
            assert recovered_submission["request_sha256"] == request_hash
            review = kb.claim_review_task(conn, tid, ttl_seconds=300)
            assert review is not None
            context = bind(conn, review, db)
            # A live claim cannot bypass the cross-role worker lock.
            with worker_slot("penny"):
                try:
                    gateway._run_task_turns(SimpleNamespace(), {}, [], context)
                except MacBookSlotBusy:
                    pass
                else:
                    raise AssertionError("Concurrent QC worker was admitted")
                assert kb.get_task(conn, tid).current_run_id == review.current_run_id
            # No actual agent needed: patched gateway intercepts the QC turn.
            result = gateway._run_task_turns(SimpleNamespace(), {}, [], context)
            assert result["completed"] is True
            expected = "ready" if fail else "done"
            assert kb.get_task(conn, tid).status == expected
            recovered = reconcile_review(conn, tid, submission_lane=policy.submission,
                review_lane=policy.review, reviewer_run_id=review.current_run_id,
                receipt_root=receipts, good_root=good, limits=limits, now=int(__import__("time").time()))
            assert recovered["status"] == "reconciled"
            if fail:
                assert not list(good.glob("[0-9a-f]*"))
                assert kb.get_task(conn, tid).assignee == "penny"
                fixture.chapter["verses"][2]["text"] = "Synthetic text 3."
                candidate.write_bytes(raw(fixture.chapter))
        assert len(list(good.glob("[0-9a-f]*"))) == 1
        assert len(list(logs.glob("*.json"))) == 4, "Expected both checks on each review"
        print(json.dumps({"status":"passed","native_cycles":2,"defect_rework":True,
            "exact_completion":True,"receipt_reconciliation":True,"live_containment":False,
            "shared_macbook_admission":True,"worker_slot_contention":True}))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    try:
        run()
    except Exception:
        logger.exception("Disposable native probe failed")
        raise SystemExit(1)
