"""Verified-unit progress reports for Penny production tasks (not estimates)."""
import argparse
import json
import logging
import os
import re
import tempfile
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from pathlib import Path

LOG = logging.getLogger(__name__)
SCHEMA = "penny.production-progress/v1"
TASK_ID = re.compile(r"^t_[A-Za-z0-9]{1,64}$")


@dataclass(frozen=True)
class Progress:
    task_id: str
    stage: str
    completed: int
    total: int
    unit: str
    observed_at: str
    scope: str = "stage"
    schema: str = SCHEMA

    @property
    def percent(self):
        return (100 * self.completed) // self.total


def validate(record):
    """Accept explicit counts only; a completed stage is not owner approval."""
    if (not isinstance(record, dict) or record.get("schema") != SCHEMA
            or not isinstance(record.get("task_id"), str) or not TASK_ID.fullmatch(record["task_id"])):
        raise ValueError("Invalid production progress identity")
    for key, limit in (("stage", 120), ("unit", 40)):
        if not isinstance(record.get(key), str) or not 0 < len(record[key].strip()) <= limit:
            raise ValueError("Invalid progress " + key)
    done, total = record.get("completed"), record.get("total")
    if (type(done) is not int or type(total) is not int or not 0 <= done <= total <= 10**9
            or total == 0):
        raise ValueError("Progress must be measured completed units between zero and total")
    scope = record.get("scope", "stage")
    if scope not in ("stage", "job"):
        raise ValueError("Progress scope must be stage or job")
    timestamp = datetime.fromisoformat(record["observed_at"])
    if timestamp.tzinfo is None:
        raise ValueError("Progress timestamp must include timezone")
    return Progress(record["task_id"], record["stage"], done, total,
                    record["unit"], record["observed_at"], scope)


def report_path(root, task_id):
    """Use a private, task-keyed path under the actual queue root."""
    if not isinstance(task_id, str) or not TASK_ID.fullmatch(task_id):
        raise ValueError("Invalid task ID")
    root = Path(root).resolve(strict=True)
    directory = root / ".production-progress"
    if directory.is_symlink():
        raise ValueError("Unsafe progress directory")
    return directory / (task_id + ".json")


def write_progress(root, task_id, stage, completed, total, unit, scope="stage"):
    """The worker calls this only after measuring completed units."""
    temp = None
    try:
        progress = validate(asdict(Progress(task_id, stage, completed, total, unit,
                                             datetime.now(timezone.utc).isoformat(), scope)))
        target = report_path(root, task_id)
        target.parent.mkdir(mode=0o700, exist_ok=True)
        if target.is_symlink():
            raise ValueError("Unsafe progress record")
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=target.parent,
                                         prefix=".progress-", delete=False) as stream:
            temp = Path(stream.name)
            json.dump(asdict(progress), stream)
            stream.write("\n")
        os.replace(temp, target)
        LOG.info("Reported %s: %d/%d %s", task_id, completed, total, unit)
        return progress
    except (OSError, ValueError, TypeError, KeyError):
        LOG.exception("Cannot persist measured progress for task %s", task_id)
        raise
    finally:
        if temp is not None and temp.exists():
            temp.unlink()


def read_progress(root, task_id):
    """Invalid or absent telemetry never manufactures a percentage."""
    if not task_id:
        return None
    try:
        path = report_path(root, task_id)
        if not path.is_file():
            return None
        if path.is_symlink() or path.stat().st_size > 8192:
            raise ValueError("Unsafe progress file")
        progress = validate(json.loads(path.read_text(encoding="utf-8")))
        if progress.task_id != task_id:
            raise ValueError("Progress/task ID mismatch")
        return progress
    except (OSError, ValueError, TypeError, KeyError):
        LOG.warning("Invalid progress telemetry for %s", task_id, exc_info=True)
        return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--queue-root", required=True, type=Path)
    parser.add_argument("--task-id", required=True)
    parser.add_argument("--stage", required=True)
    parser.add_argument("--completed", required=True, type=int)
    parser.add_argument("--total", required=True, type=int)
    parser.add_argument("--unit", required=True)
    parser.add_argument("--scope", choices=("stage", "job"), default="stage")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    try:
        write_progress(args.queue_root, args.task_id, args.stage, args.completed,
                       args.total, args.unit, args.scope)
    except (OSError, ValueError, TypeError, KeyError):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
