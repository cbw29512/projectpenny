"""Print the same validated queue projection as the website for owner comparison."""
import argparse
import json
import logging
from pathlib import Path

from penny_originals.dashboard_state import load_dashboard

LOG = logging.getLogger(__name__)


def audit(root):
    """Read-only state evidence; no secrets, model calls or task mutations."""
    result = load_dashboard(root)
    sections = {name: getattr(result, name) for name in ("review", "working", "attention", "finished")}
    fresh = result.board_note.startswith("Worker board refreshed ")
    return {
        "board": result.board_note,
        "running": sum(item.worker_status == "running" for item in result.working) if fresh else None,
        "counts": {name: len(items) for name, items in sections.items()},
        "unreadable": result.unreadable,
        "other_tasks": len(result.other),
        "items": {
            name: [{"job_id": item.job_id, "task_id": item.task_id,
                    "title": item.title, "status": item.status,
                    "last_worker_failure": item.failure_note}
                   for item in items] for name, items in sections.items()
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--queue-root", type=Path, required=True)
    args = parser.parse_args()
    try:
        print(json.dumps(audit(args.queue_root), indent=2))
    except (OSError, ValueError, TypeError):
        LOG.exception("Dashboard state unavailable")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
