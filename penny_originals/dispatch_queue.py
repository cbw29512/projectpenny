"""Poll the review queue and idempotently hand queued owner changes to Hermes."""
import argparse
import fcntl
import logging
import os
from pathlib import Path

from penny_originals.dispatch_regeneration import dispatch
from penny_originals.dashboard_board import collect_board
from penny_originals.learning_capture import capture_owner_feedback
from penny_originals.worker_failure_capture import capture_worker_failures

LOG = logging.getLogger(__name__)


def process_queue(queue_root, hermes_bin, profile, board, workspace):
    """Dispatch each queued request once; leave failed requests retryable."""
    try:
        root = Path(queue_root).expanduser().resolve(strict=True)
        if not root.is_dir():
            raise ValueError("Review queue root must be a directory")
        lock_root = Path.home() / "Penny" / "Locks"
        lock_root.mkdir(mode=0o700, parents=True, exist_ok=True)
        lock_path = lock_root / "regeneration-dispatch.lock"
        with lock_path.open("a", encoding="utf-8") as lock:
            try:
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                LOG.info("Another regeneration dispatcher is active; skipping this pass")
                return []
            outcomes = []
            for package in sorted(root.iterdir()):
                if package.is_symlink() or not package.is_dir() or not (package / "regeneration-request.json").is_file():
                    continue
                try:
                    outcome = dispatch(package, hermes_bin, profile, board, workspace)
                    if outcome.get("status") == "DISPATCHED":
                        outcomes.append({"job_id": package.name, **outcome})
                except Exception:
                    LOG.exception("Regeneration dispatch failed; inspect saved request status: %s", package)
            return outcomes
    except (OSError, ValueError, TypeError):
        LOG.exception("Regeneration queue scan failed")
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--queue-root", required=True, type=Path)
    parser.add_argument("--hermes-bin", required=True)
    parser.add_argument("--profile", default="penny")
    parser.add_argument("--board", default="penny-business")
    parser.add_argument("--workspace", required=True, type=Path)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    try:
        try:
            capture_owner_feedback(args.queue_root)
        except (OSError, ValueError, TypeError):
            LOG.exception("Learning capture failed; retaining original owner decisions")
        outcomes = process_queue(args.queue_root, args.hermes_bin, args.profile,
                                 args.board, args.workspace)
        LOG.info("Dispatched %d regeneration request(s)", len(outcomes))
        # The existing periodic dispatcher also records a read-only worker board.
        # If the CLI is unavailable, dispatch still succeeds and the UI shows the last snapshot.
        try:
            collect_board(args.queue_root, args.hermes_bin, args.profile, args.board)
        except Exception:
            LOG.warning("Worker board snapshot unavailable; regeneration dispatch is unaffected")
        else:
            try:
                capture_worker_failures(args.queue_root, args.hermes_bin, args.profile, args.board)
            except (OSError, ValueError, TypeError):
                LOG.warning("Worker failure capture unavailable; retaining owner requests")
    except (OSError, ValueError, TypeError):
        LOG.exception("Regeneration queue poll failed")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
