"""Durable evidence and reusable lessons; no automatic model-weight training."""
import hashlib
import json
import logging
import os
import re
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path

LOG = logging.getLogger(__name__)
FAILURE_ID = re.compile(r"^failure_[a-f0-9]{24}$")
JOB_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
CATEGORIES = ("owner_feedback", "submission_failure", "production_failure", "dispatch_failure")


def _folder(root):
    folder = Path(root).resolve(strict=True) / ".learning"
    if folder.is_symlink():
        raise ValueError("Unsafe learning directory")
    folder.mkdir(mode=0o700, exist_ok=True)
    return folder


def _text(value, name, limit=2000):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError("Missing or invalid " + name)
    return value.strip()


def _put_once(path, record):
    """Atomically publish a new immutable record; repeated polls never duplicate it."""
    if path.exists() or path.is_symlink():
        if path.is_symlink() or not path.is_file():
            raise ValueError("Unsafe existing learning record")
        return
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                         prefix=".learning-", delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(record, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
        try:
            os.link(temporary, path)
        except FileExistsError:
            if path.is_symlink() or not path.is_file():
                raise ValueError("Unsafe existing learning record")
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def record_failure(root, job_id, category, evidence, occurrence_id=None, worker_outcome=None):
    """Preserve observable evidence without guessing why a failure occurred."""
    try:
        if not isinstance(job_id, str) or not JOB_ID.fullmatch(job_id):
            raise ValueError("Invalid failure job ID")
        if category not in CATEGORIES:
            raise ValueError("Invalid failure category")
        evidence = _text(evidence, "failure evidence", 4000)
        # An owner decision is a single durable event that is scanned repeatedly.
        # Distinct technical/production attempts with the same error are still distinct failures.
        worker_run = None
        if occurrence_id is not None:
            if (category != "production_failure" or not isinstance(occurrence_id, str)
                    or not re.fullmatch(r"hermes:t_[A-Za-z0-9]{1,64}:run:[0-9]{1,16}", occurrence_id)):
                raise ValueError("Invalid worker failure occurrence identity")
            if worker_outcome not in ("timed_out", "crashed", "failed", "blocked"):
                raise ValueError("Invalid closed worker outcome")
            _, task_id, _, run_id = occurrence_id.split(":")
            if int(run_id) < 1:
                raise ValueError("Invalid worker run ID")
            worker_run = {"task_id": task_id, "run_id": int(run_id), "outcome": worker_outcome}
            occurrence = occurrence_id
            # A closed Hermes attempt is one event, even when polled repeatedly.
            identity = json.dumps([job_id, category, occurrence], ensure_ascii=False)
        else:
            if worker_outcome is not None:
                raise ValueError("Worker outcome requires an occurrence identity")
            occurrence = "" if category == "owner_feedback" else uuid.uuid4().hex
            identity = json.dumps([job_id, category, evidence, occurrence], ensure_ascii=False)
        failure_id = "failure_" + hashlib.sha256(identity.encode()).hexdigest()[:24]
        record = {"schema": "penny.learning-failure/v1", "failure_id": failure_id,
                  "job_id": job_id, "category": category, "evidence": evidence,
                  "occurrence": occurrence,
                  "status": "NEEDS_DIAGNOSIS",
                  "recorded_at": datetime.now(timezone.utc).isoformat()}
        if worker_run is not None:
            record["worker_run"] = worker_run
        _put_once(_folder(root) / (failure_id + ".json"), record)
        return failure_id
    except (OSError, ValueError, TypeError):
        LOG.exception("Unable to record failure for %s", job_id)
        raise


def record_lesson(root, failure_id, root_cause, preventive_check, verification):
    """Accept a worker-reported corrective check linked to preserved failure evidence."""
    try:
        if not isinstance(failure_id, str) or not FAILURE_ID.fullmatch(failure_id):
            raise ValueError("Invalid failure ID")
        folder = _folder(root)
        source = folder / (failure_id + ".json")
        if source.is_symlink() or not source.is_file():
            raise ValueError("Lesson must reference an existing failure")
        failure = json.loads(source.read_text(encoding="utf-8"))
        if failure.get("schema") != "penny.learning-failure/v1" or failure.get("failure_id") != failure_id:
            raise ValueError("Failure record is invalid")
        record = {"schema": "penny.learning-lesson/v1", "failure_id": failure_id,
                  "root_cause": _text(root_cause, "root cause"),
                  "preventive_check": _text(preventive_check, "preventive check"),
                  "verification": _text(verification, "verification evidence"),
                  "status": "WORKER_REPORTED_CHECK", "owner_approved": False}
        identity = hashlib.sha256(json.dumps(record, sort_keys=True).encode()).hexdigest()[:24]
        record["recorded_at"] = datetime.now(timezone.utc).isoformat()
        _put_once(folder / ("lesson_" + identity + ".json"), record)
        return identity
    except (OSError, ValueError, TypeError, KeyError):
        LOG.exception("Unable to record lesson for %s", failure_id)
        raise


def list_records(root):
    """Return private learning evidence and reported checks, never synthetic approvals."""
    try:
        rows = []
        # A dashboard read must not create any files or directories.
        folder = Path(root).resolve(strict=True) / ".learning"
        if folder.is_symlink() or (folder.exists() and not folder.is_dir()):
            raise ValueError("Unsafe learning directory")
        if not folder.is_dir():
            return rows
        for path in sorted(folder.glob("*.json")):
            if path.is_symlink() or not path.is_file() or path.stat().st_size > 32768:
                continue
            try:
                record = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(record, dict) and record.get("schema") in (
                    "penny.learning-failure/v1", "penny.learning-lesson/v1"):
                    rows.append(record)
            except (OSError, ValueError):
                LOG.warning("Ignoring unreadable learning record %s", path.name)
        return rows
    except (OSError, ValueError, TypeError):
        LOG.exception("Cannot load learning records")
        raise
