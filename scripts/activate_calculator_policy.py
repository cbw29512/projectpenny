"""Activate the existing held calculator using the qualified native state machine.

The owner must explicitly approve the exact staged digest and limited physical
commissioning evidence. No new task, scheduler, model download or DB schema.
Default is read-only; --apply publishes and releases only this existing card.
"""
import argparse
from contextlib import closing
from dataclasses import replace
import logging
import os
from pathlib import Path
import sqlite3
import subprocess
import sys

from install_bound_held import check_boards
from install_p01_policy_held import held_publication
from p01_local_policy_recovery import gateway_lifecycle
from p01_local_readiness import check_held_card, check_producer_resume
from provision_native_production_policy import approved_bytes

logger = logging.getLogger(__name__)
TASK = "t_195fa06f"
REV = "b11325a46867e6e57df3f597c5c1a5be3b146340"


def check_card(conn, policy, kb):
    """Refuse active, foreign or legacy self-review cards before publication."""
    try:
        task = kb.get_task(conn, TASK)
        if task is None or task.workspace_path != policy.submission.workspace:
            raise ValueError("Calculator task identity differs")
        check_held_card(conn, task, TASK)
        check_producer_resume(conn, kb, TASK)
        return task
    except Exception:
        logger.exception("Calculator native release check failed")
        raise


def release_card(conn, policy, kb):
    """Only the native transition may resume the existing producer."""
    try:
        check_card(conn, policy, kb)
        if kb.unblock_task(conn, TASK) is not True:
            raise RuntimeError("Native calculator unblock refused")
    except Exception:
        logger.exception("Calculator native release failed")
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate-root", required=True, type=Path)
    parser.add_argument("--expected-sha256", required=True)
    parser.add_argument("--apply", action="store_true",
        help="Owner approval of exact staged policy and scoped commissioning; publish and release")
    args = parser.parse_args()
    try:
        if sys.platform != "darwin":
            raise ValueError("MacBook owner activation only")
        os.umask(0o077)
        home = Path.home().resolve(strict=True)
        live = home/".hermes/hermes-agent"
        repo = Path(__file__).resolve().parents[1]
        cli = home/".local/bin/hermes"
        if subprocess.check_output(["git","-C",str(repo),"rev-parse","HEAD"],
                                   text=True,timeout=10).strip() != REV:
            raise ValueError("Use the exact installed qualified checkout")
        sys.path.insert(0,str(live))
        from penny.qc.bound_runtime_policy import validate_policy, load_policy
        from penny.qc.calculator_contract import validate_lane_contract
        from penny.qc.common import canonical_sha256, digest
        from penny.qc.ollama_transport import strict_json, local_request
        from penny.qc.private_record import read_private_record
        from penny.qc.semantic_adapter import prepare_inspection, validate_residency
        from penny.qc.workspace_capture import snapshot_workspace
        from penny.qc.calculator_suite import verify_suite
        from penny.qc.macbook_admission import DispatchAdmission
        from hermes_cli import kanban_db as kb
        from hermes_cli.kanban_db_connect import connect_closing
        from hermes_cli.gateway import find_gateway_pids
        from hermes_cli.kanban_db_dispatch import _worker_alive
        root = home/".penny-native"
        expected = digest(args.expected_sha256,"owner-approved calculator policy digest")
        key = canonical_sha256({"board":"penny-business","task_id":TASK})
        raw = approved_bytes(args.candidate_root,key,expected,read_record=read_private_record)
        policy = validate_policy(strict_json(raw),TASK,root=root)
        validate_lane_contract(policy.submission,policy.review_policy,policy.reference)
        baseline = load_policy("t_15b3dc44")
        if (policy.remote is not None or policy.review.correction_limit != 1
                or policy.review_policy.model != replace(baseline.review_policy.model,max_prompt_bytes=65536)):
            raise ValueError("Calculator must use the qualified local reviewer and one correction")
        cfg = policy.review_policy.model
        db = Path(policy.db)
        command = [sys.executable,"-B",str(repo/"scripts/provision_native_production_policy.py"),
                   "--task-id",TASK,"--candidate-root",str(args.candidate_root),
                   "--expected-sha256",expected]

        def pids():
            return set(find_gateway_pids(all_profiles=True))
        def check():
            check_boards(home/".hermes",_worker_alive)
            with closing(sqlite3.connect(db.as_uri()+"?mode=ro",uri=True,timeout=5)) as conn:
                conn.row_factory = sqlite3.Row
                conn.execute("PRAGMA query_only=ON")
                check_card(conn,policy,kb)
                if DispatchAdmission(conn).deferred("qc","review"):
                    raise ValueError("Shared MacBook worker slot unavailable")
            artifacts = snapshot_workspace(policy.submission.workspace,
                policy.submission.approved_paths,limits=policy.limits)
            verify_suite(artifacts["test.js"])
            for criterion,paths in policy.review_policy.semantic_map.items():
                for path in paths:
                    prepare_inspection(cfg,dict(policy.submission.criteria)[criterion],artifacts[path])
            validate_residency(cfg,local_request("/api/ps",timeout=10,
                max_response_bytes=cfg.max_response_bytes)["models"],exclusive=True)

        def plan():
            subprocess.run(command,check=True,timeout=60)
        def publish():
            subprocess.run(command+["--apply"],check=True,timeout=60)
        service,wait = gateway_lifecycle(cli,pids)
        if not args.apply:
            plan()
            check()
            if len(pids()) != 1:
                raise ValueError("Expected one existing gateway")
            print("CALCULATOR ACTIVATION PLAN VALID; CARD HELD")
            return 0
        held_publication(plan=plan,publish=publish,check=check,pids=pids,
                         service=service,wait=wait)
        if read_private_record(root,key,max_bytes=8*1024*1024) != raw or load_policy(TASK) != policy:
            raise RuntimeError("Installed calculator policy differs")
        check()
        with connect_closing(db) as conn:
            release_card(conn,policy,kb)
        print("CALCULATOR RELEASED TO PENNY; NATIVE HERMES DISPATCH ENABLED")
        return 0
    except Exception as exc:
        logger.error("Calculator activation stopped (%s): %s",type(exc).__name__,str(exc)[:240])
        return 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
