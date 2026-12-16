"""Versioned replacement receipt embedded in a validated review manifest."""
import re

SCHEMA = "penny.review-revision/v1"
JOB_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
TASK_ID = re.compile(r"^t_[A-Za-z0-9]{1,64}$")
SHA256 = re.compile(r"^[a-f0-9]{64}$")


def validate_revision(raw, child_job_id):
    """Require explicit lineage; a similarly named video is not evidence of revision."""
    if not isinstance(raw, dict) or raw.get("schema") != SCHEMA:
        raise ValueError("Invalid revision receipt schema")
    parent = raw.get("parent_job_id")
    task = raw.get("task_id")
    if (not isinstance(parent, str) or not JOB_ID.fullmatch(parent)
            or parent == child_job_id or not isinstance(task, str) or not TASK_ID.fullmatch(task)):
        raise ValueError("Invalid revision parent or task identity")
    for field in ("source_sha256", "replacement_video_sha256", "replacement_captions_sha256"):
        value = raw.get(field)
        if not isinstance(value, str) or not SHA256.fullmatch(value):
            raise ValueError("Invalid revision digest: " + field)
    return raw
