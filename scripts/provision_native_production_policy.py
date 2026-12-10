"""Provision an exact owner-approved native policy without releasing a card."""
import argparse
from contextlib import closing
from hashlib import sha256
import logging
import os
from pathlib import Path
import sqlite3
import sys

logger = logging.getLogger(__name__)
MAX_BYTES = 8 * 1024 * 1024


def approved_bytes(root, key, expected, *, read_record):
    """Require an independently approved digest, never trust a staged filename."""
    raw = read_record(root, key, max_bytes=MAX_BYTES)
    if sha256(raw).hexdigest() != expected:
        raise ValueError("Owner-approved policy digest mismatch")
    return raw


def check_task(db, task_id, workspace):
    """Check the actual existing card without initializing or writing SQLite."""
    with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True,
                                 timeout=5)) as conn:
        conn.execute("PRAGMA query_only=ON")
        row = conn.execute(
            "SELECT status, workspace_path, assignee, workspace_kind FROM tasks WHERE id=?",
            (task_id,)).fetchone()
    if row is None or (row[0], row[2], row[3]) != ("blocked", "penny", "dir"):
        raise ValueError("Production card must exist and remain blocked")
    if row[1] != workspace or Path(row[1]).resolve(strict=True) != Path(workspace):
        raise ValueError("Existing card workspace differs from approved policy")


def check_disjoint(stage, *protected):
    for other in map(Path, protected):
        if stage.is_relative_to(other) or other.is_relative_to(stage):
            raise ValueError("Staged approval overlaps policy or producer storage")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task-id", required=True)
    parser.add_argument("--candidate-root", required=True, type=Path)
    parser.add_argument("--expected-sha256", required=True)
    parser.add_argument("--apply", action="store_true",
                        help="Publish only in an owner-controlled stopped gateway window")
    args = parser.parse_args()
    try:
        if sys.platform != "darwin":
            raise ValueError("MacBook owner maintenance only")
        os.umask(0o077)
        home = Path.home().resolve(strict=True)
        live = home / ".hermes/hermes-agent"
        if live.resolve(strict=True) != live:
            raise ValueError("Unexpected native source location")
        sys.path.insert(0, str(live))
        # Reuse the installed validator, not a newer checkout's policy schema.
        from penny.qc import bound_runtime_policy as runtime
        from penny.qc.common import canonical_sha256, digest
        from penny.qc.ollama_transport import strict_json
        from penny.qc.private_record import (
            persist_private_record, read_private_record)
        if Path(runtime.__file__).resolve() != live / "penny/qc/bound_runtime_policy.py":
            raise ValueError("Unexpected installed policy validator")
        from hermes_cli.gateway import find_gateway_pids
        from hermes_cli.kanban_db_dispatch import _worker_alive
        from install_bound_held import check_boards

        root = home / ".penny-native"
        stage = args.candidate_root
        if not stage.is_absolute() or stage.resolve(strict=True) != stage:
            raise ValueError("Candidate root must be canonical and private")
        expected = digest(args.expected_sha256, "owner-approved policy digest")
        key = canonical_sha256({"board": "penny-business",
                                "task_id": args.task_id})
        raw = approved_bytes(stage, key, expected, read_record=read_private_record)
        row = strict_json(raw)
        policy = runtime.validate_policy(row, args.task_id, root=root)
        if policy.review.correction_limit != 1:
            raise ValueError("New production policy requires one correction (two reviewed attempts)")
        if policy.submission.contract_id == "containment-owner-only":
            raise ValueError("Containment probes cannot be provisioned as production")
        check_disjoint(stage, root, policy.submission.workspace, policy.db,
                       policy.submission.archive_root, policy.log_root,
                       policy.receipt_root, policy.good_root)
        from penny.qc.private_record import open_private_root
        for directory in (root, policy.submission.archive_root, policy.log_root,
                          policy.receipt_root, policy.good_root):
            os.close(open_private_root(directory))
        from provision_browser_credential import prepare_browser_credential, publish_browser_credential
        browser_roots = (root, stage, policy.db, policy.submission.workspace,
                         policy.submission.archive_root, policy.log_root,
                         policy.receipt_root, policy.good_root)
        browser_credential = (prepare_browser_credential(policy.browser_link, stage,
            protected_paths=browser_roots) if policy.browser_link is not None else None)
        credential = None
        if policy.remote is not None:
            from penny.qc.reviewer_credentials import read_reviewer, reviewer_key, ReviewerReference
            from penny.qc.bound_remote_review import parse_remote
            check_disjoint(stage, policy.remote.root)
            os.close(open_private_root(policy.remote.root))
            try:
                remote = read_reviewer(policy.remote)
            except FileNotFoundError:
                # The approved policy digest binds the exact private credential
                # record. Stage it separately; no secret enters the policy.
                staged_ref = ReviewerReference(args.task_id,
                    policy.remote.credential_sha256, stage)
                remote = read_reviewer(staged_ref)
                credential = read_private_record(stage, reviewer_key(args.task_id),
                    max_bytes=16384)
                if sha256(credential).hexdigest() != policy.remote.credential_sha256:
                    raise ValueError("Staged reviewer credential changed")
            parse_remote(remote, workspace=policy.submission.workspace)
        db = home / ".hermes/kanban/boards/penny-business/kanban.db"
        if Path(policy.db) != db.resolve(strict=True):
            raise ValueError("Policy does not bind the existing business board")
        check_task(db, args.task_id, policy.submission.workspace)

        try:
            existing = read_private_record(root, key, max_bytes=MAX_BYTES)
        except FileNotFoundError:
            existing = None
        if existing is not None and existing != raw:
            raise ValueError("Existing policy differs; no replacement permitted")

        if not args.apply:
            print("PLAN VALID; no policy or task change")
            return 0

        # An external owner-controlled maintenance window is still required.
        # Never start/stop services or alter native task state here.
        if find_gateway_pids(all_profiles=True):
            raise ValueError("Stop existing gateway before policy publication")
        check_boards(home / ".hermes", _worker_alive)
        check_task(db, args.task_id, policy.submission.workspace)
        if find_gateway_pids(all_profiles=True):
            raise ValueError("Gateway restarted during maintenance")
        # Publish the exact credential before its policy reference. A stopped
        # window and no-overwrite publication permit exact retry if interrupted.
        if credential is not None:
            persist_private_record(policy.remote.root, reviewer_key(args.task_id), credential)
        if policy.remote is not None:
            parse_remote(read_reviewer(policy.remote), workspace=policy.submission.workspace)
        if policy.browser_link is not None:
            publish_browser_credential(policy.browser_link, browser_credential,
                                       protected_paths=browser_roots)
        if find_gateway_pids(all_profiles=True):
            raise ValueError("Gateway restarted during credential publication")
        # Immutable no-overwrite publication; exact replay is safe.
        persist_private_record(root, key, raw)
        if read_private_record(root, key, max_bytes=MAX_BYTES) != raw:
            raise RuntimeError("Published policy readback differs")
        runtime.load_policy(args.task_id, root=root)
        print("POLICY PRESENT AND VALIDATED; card remains blocked; not commissioned")
        return 0
    except Exception as exc:
        # Policy/reference/credential data must never enter operator logs.
        logger.error("Policy provisioning stopped (%s)", type(exc).__name__)
        return 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
