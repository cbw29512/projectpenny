#!/usr/bin/env python3
"""Owner-invoked read-only product review projection; no publication or recovery."""
import argparse
from contextlib import closing
import json
import logging
from pathlib import Path
import sqlite3
import subprocess
import sys
from time import monotonic, time

REPO = Path(__file__).resolve().parents[1]
# The observer invokes this file with -I. Bind native imports BEFORE
# any Penny module is loaded. Imported library/test callers keep their
# normal repository namespace; the live CLI never adds the checkout root.
if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from review_metrics_runtime import bind, verify_modules
    bootstrap = argparse.ArgumentParser(add_help=False)
    bootstrap.add_argument("--hermes-root", type=Path, required=True)
    native_root = bind(bootstrap.parse_known_args()[0].hermes_root)
else:
    sys.path.insert(0, str(REPO))
from penny.qc.bound_runtime_policy import load_policy
from penny.qc.common import canonical_sha256, text
from penny.qc.private_record import open_private_root, read_private_record
from penny.qc.ollama_transport import strict_json
import os
import re
from penny.qc.review_history_metrics import MAX_TASKS, project_review_history
from penny.qc.review_metrics_transport import validate_review_metrics
from penny.runtime.bound_proposal_policy import SCHEMA, SOURCE_SCHEMA, CAPTURE_SCHEMA

PROPOSAL_SCHEMAS = frozenset((SCHEMA, SOURCE_SCHEMA, CAPTURE_SCHEMA))

logger = logging.getLogger(__name__)
HERMES_REVISION = "a6d60eda2aa6d0bf59189a79647ca8e35600a141"


def read_metrics(task_ids, *, now, loader=load_policy, include_attempts=False):
    """Explicit owner-approved task IDs only; hold a consistent SQLite read."""
    try:
        if type(include_attempts) is not bool:
            raise ValueError("Invalid owner detail option")
        if not 1 <= len(task_ids) <= MAX_TASKS or len(set(task_ids)) != len(task_ids):
            raise ValueError("Invalid explicit task scope")
        # A policy may be rejected by the current production gate. Keep its
        # absence visible instead of silently counting it as a clean review.
        policies = {}
        for task_id in task_ids:
            try:
                policies[task_id] = loader(task_id)
            except Exception as exc:
                # Only fixed, known validator messages may cross the diagnostic
                # boundary. Never log arbitrary policy data or exception text.
                reason = str(exc) if type(exc) is ValueError else ""
                allowed = {
                    "Required product check coverage is not implemented",
                    "Missing or duplicate approved criteria",
                    "Owner criterion maps must be objects",
                    "Owner criterion maps must form an exact disjoint partition",
                    "Execution criterion needs explicit check IDs",
                    "Duplicate required check ID",
                    "Required product candidate is not in approved artifacts",
                    "Required execution criterion has no approved executor",
                    "Semantic criterion requires explicit artifacts",
                    "Unapproved or duplicate semantic artifact",
                    "Live P01 requires edition reconciliation and all original deliverables",
                    "Independent owner answer key required",
                }
                logger.warning("Policy excluded from verified scope: %s",
                               reason if reason in allowed else type(exc).__name__)
        unavailable = len(task_ids)-len(policies)
        if not policies:
            # No readable contract means no review coverage at all.
            summary = validate_review_metrics({
                "schema": "penny-product-review-metrics/v2", "sampled_at": now,
                "scope": "protected-product-policy-records", "tasks": len(task_ids),
                "validated_policies": 0, "unavailable_policies": unavailable,
                "candidate_attempts": None, "verified_attempts": None,
                "unverified_attempts": None, "verdicts": None, "inspection_usage": None,
            }, now)
            return {**summary, "attempts": None} if include_attempts else summary
        paths = {Path(policy.db) for policy in policies.values()}
        if len(paths) != 1:
            raise ValueError("Mixed native database scope")
        path = paths.pop()
        if not path.is_absolute() or path.resolve(strict=True) != path or not path.is_file():
            raise ValueError("Unexpected native DB location")
        with closing(sqlite3.connect(path.as_uri()+"?mode=ro", uri=True, timeout=1)) as conn:
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA query_only=ON")
            conn.execute("PRAGMA trusted_schema=OFF")
            deadline = monotonic()+5
            conn.set_progress_handler(lambda: int(monotonic()>deadline), 1000)
            # Bound input before native helpers allocate their row lists.
            conn.execute("BEGIN")
            for task_id in policies:
                for table, cap in (("task_events", 2000), ("task_runs", 200)):
                    count = conn.execute(
                        f"SELECT COUNT(*) FROM {table} WHERE task_id=?", (task_id,)).fetchone()[0]
                    if count > cap:
                        raise ValueError("Review history exceeds bounded scope")
            row = project_review_history(conn, policies, now=now, include_attempts=True) if include_attempts else project_review_history(conn, policies, now=now)
            conn.rollback()
        # Preserve the read's timestamp. The receiving boundary checks actual age.
        if row is None:
            return None
        # The reconciler counts only eligible policies; expose total scope and
        # excluded coverage separately, without claiming all-company totals.
        row = {**row, "tasks": len(task_ids), "validated_policies": len(policies),
               "unavailable_policies": unavailable}
        attempts = row.pop("attempts") if include_attempts else None
        summary = validate_review_metrics(row, now)
        return {**summary, "attempts": attempts} if include_attempts else summary
    except Exception as exc:
        logger.warning("Native review projection unavailable (%s)", type(exc).__name__)
        return None


def discover_approved(root):
    """Read only canonical, protected penny-business policy records.

    Refuse incomplete or oversized scope rather than cherry-pick approvals.
    Never publish policy contents or task identities.
    """
    try:
        fd = open_private_root(root)
        try:
            names = []
            with os.scandir(fd) as entries:
                for entry in entries:
                    if re.fullmatch(r"[a-f0-9]{64}\.json", entry.name):
                        names.append(entry.name)
                        if len(names) > MAX_TASKS:
                            raise ValueError("Approved policy scope exceeds bound")
        finally:
            os.close(fd)
        task_ids = []
        for name in sorted(names):
            row = strict_json(read_private_record(root, name[:-5], max_bytes=8*1024*1024))
            # Proposal and product policies share this protected namespace.
            # Only known proposal schemas carry identity in the nested lane.
            # Check the digest-keyed identity before excluding the proposal
            # from this product-only projection. Unknown records fail closed.
            is_proposal = row.get("schema") in PROPOSAL_SCHEMAS
            identity = row["lane"] if is_proposal else row
            task_id = text(identity["task_id"], "task ID", 160)
            if (identity["board"] != "penny-business"
                    or canonical_sha256({"board": "penny-business", "task_id": task_id}) != name[:-5]):
                raise ValueError("Unexpected protected policy record")
            if not is_proposal:
                task_ids.append(task_id)
        if not task_ids or len(set(task_ids)) != len(task_ids):
            raise ValueError("No unique approved policy scope")
        return task_ids
    except Exception as exc:
        logger.warning("Approved scope unavailable (%s)", type(exc).__name__)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hermes-root", type=Path, required=True)
    scope = parser.add_mutually_exclusive_group(required=True)
    scope.add_argument("--task-id", action="append")
    scope.add_argument("--discover-approved", action="store_true")
    parser.add_argument("--include-attempts", action="store_true",
                        help="Owner-only task/run and receipt identities; not a dashboard feed")
    args = parser.parse_args()
    try:
        root = args.hermes_root.resolve(strict=True)
        revision = subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"],
                                           text=True, timeout=5).strip()
        if revision != HERMES_REVISION:
            raise ValueError("Native source revision differs from qualified base")
        # Owner supplies the existing qualified native environment. This check
        # pins the source base; it is not a new runtime qualification.
        from hermes_cli import kanban_db
        if __name__ == "__main__":
            from penny.qc import bound_runtime_policy, review_history_metrics, review_metrics_transport
            from penny.runtime import bound_proposal_policy
            verify_modules(native_root, (bound_runtime_policy, review_history_metrics,
                review_metrics_transport, bound_proposal_policy, kanban_db))
        if Path(kanban_db.__file__).resolve() != root/"hermes_cli/kanban_db.py":
            raise ValueError("Unexpected native kernel import")
        task_ids = discover_approved(Path.home()/".penny-native") if args.discover_approved else args.task_id
        row = read_metrics(task_ids, now=int(time()), include_attempts=args.include_attempts)
        print(json.dumps(row, allow_nan=False))
        return 0 if row is not None else 1
    except Exception as exc:
        logger.error("Review metrics read stopped (%s)", type(exc).__name__)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
