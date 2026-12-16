"""Capture closed worker failure attempts from the existing trusted Hermes CLI."""
import argparse
import json
import logging
import re
import subprocess
from pathlib import Path

from penny_originals.dashboard_board import collect_board, load_board, MAX_BYTES
from penny_originals.dashboard_state import read_regeneration
from penny_originals.learning_store import record_failure
from penny_originals.owner_review import load_package
from penny_originals.state_io import worker_environment
from penny_originals.revision_link import request_for

LOG = logging.getLogger(__name__)
TASK_ID = re.compile(r"^t_[A-Za-z0-9]{1,64}$")
FAILURES = frozenset(("timed_out", "crashed", "failed", "blocked"))
CHECK_STATES = frozenset(("blocked", "done", "archived", "ready"))


def closed_failures(raw, task_id):
    """Read only structured run identities and explicit terminal failure outcomes."""
    if (not isinstance(raw, dict) or not isinstance(raw.get("task"), dict)
            or raw["task"].get("id") != task_id or not isinstance(raw.get("runs"), list)):
        raise ValueError("Unsupported or mismatched Hermes task history")
    if len(raw["runs"]) > 5000:
        raise ValueError("Too many worker runs")
    for row in raw["runs"]:
        if not isinstance(row, dict):
            raise ValueError("Invalid worker run row")
        outcome = row.get("outcome") or row.get("status")
        if not isinstance(outcome, str) or outcome not in FAILURES:
            continue
        run_id = row.get("id")
        if (type(run_id) is not int or not 0 < run_id < 10**16
                or row.get("ended_at") is None):
            raise ValueError("Worker failure has no closed attempt identity")
        if row.get("task_id", task_id) != task_id:
            raise ValueError("Worker run belongs to a different task")
        yield run_id, outcome


def read_history(hermes_bin, profile, board, task_id):
    """Use a supported read-only CLI; do not load an LLM or mutate task state."""
    if not TASK_ID.fullmatch(task_id):
        raise ValueError("Invalid task ID")
    completed = subprocess.run(
        [str(hermes_bin), "-p", profile, "kanban", "--board", board, "show", task_id, "--json"],
        check=True, capture_output=True, timeout=20, env=worker_environment(),
    )
    if len(completed.stdout) > MAX_BYTES:
        raise ValueError("Worker history exceeds inventory limit")
    return json.loads(completed.stdout)


def capture_worker_failures(queue_root, hermes_bin, profile, board):
    """Reconcile only owner-linked, dispatched regeneration attempts; never retry work."""
    root = Path(queue_root).resolve(strict=True)
    tasks, note = load_board(root)
    if not note.startswith("Worker board refreshed "):
        return []
    captured = []
    for package in root.iterdir():
        if (package.is_symlink() or not package.is_dir()
                or not (package / "regeneration-request.json").is_file()):
            continue
        try:
            review = load_package(package / "review.json")
            # Do not warn about requests that have not yet been dispatched.
            _, task_id = read_regeneration(package, review)
            if review["state"] != "CHANGES_REQUESTED" or not task_id:
                continue
            _, review, request = request_for(root, package.name)
            task_id = request.get("task_id")
            if not isinstance(task_id, str) or not TASK_ID.fullmatch(task_id):
                continue
            state = tasks.get(task_id, {})
            if state.get("status") not in CHECK_STATES:
                continue
            # Task ID is from the owner's durable request, not title matching.
            raw = read_history(hermes_bin, profile, board, task_id)
            failures = list(closed_failures(raw, task_id))
            for run_id, outcome in failures:
                occurrence = "hermes:" + task_id + ":run:" + str(run_id)
                # Avoid collecting provider output, prompts, or arbitrary log text.
                evidence = (f"Hermes task {task_id} run {run_id}: closed worker outcome "
                            f"{outcome}. Inspect local task/session history for diagnosis.")
                failure_id = record_failure(root, review["job_id"], "production_failure",
                                            evidence, occurrence_id=occurrence, worker_outcome=outcome)
                captured.append(failure_id)
        except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError):
            LOG.warning("Worker failure evidence unavailable for %s; leaving task untouched",
                        package.name, exc_info=False)
    return captured


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--queue-root", required=True, type=Path)
    parser.add_argument("--hermes-bin", required=True)
    parser.add_argument("--profile", default="penny")
    parser.add_argument("--board", default="penny-business")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    try:
        # Fresh read-only board snapshot; no dispatch or worker execution.
        collect_board(args.queue_root, args.hermes_bin, args.profile, args.board)
        ids = capture_worker_failures(args.queue_root, args.hermes_bin, args.profile, args.board)
        print(json.dumps({"observed_failure_ids": ids}, indent=2))
    except (OSError, ValueError, TypeError, subprocess.SubprocessError):
        LOG.exception("Cannot reconcile worker failure history")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
