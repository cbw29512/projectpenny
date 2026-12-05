"""Allowlist QC diagnostic checkpoints at every read-only transport boundary."""
import json
import logging
from pathlib import Path
import re

logger = logging.getLogger(__name__)
MAX_BYTES = 4096
FIELDS = frozenset(("schema", "run_id", "state", "sampled_at", "started_at",
                    "case_count", "completed", "correct", "valid", "grounded",
                    "critical_accepts", "current_case"))


def validate_qc_exam(row, now):
    if row is None:
        return None
    try:
        if type(row) is not dict or set(row) != FIELDS:
            raise ValueError("Unexpected checkpoint fields")
        if row["schema"] != "penny-qc-exam/v1" or not isinstance(row["run_id"], str):
            raise ValueError("Invalid checkpoint identity")
        if not re.fullmatch(r"[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}", row["run_id"]):
            raise ValueError("Invalid run ID")
        if row["state"] not in ("running", "completed", "aborted"):
            raise ValueError("Invalid diagnostic state")
        nums = ("sampled_at", "started_at", "case_count", "completed", "correct",
                "valid", "grounded", "critical_accepts")
        if any(type(row[k]) is not int or not 0 <= row[k] <= 2**53 - 1 for k in nums):
            raise ValueError("Invalid checkpoint number")
        if not row["started_at"] <= row["sampled_at"] <= now + 2:
            raise ValueError("Invalid checkpoint timestamp")
        if row["case_count"] not in (1, 24):
            raise ValueError("Unknown diagnostic suite size")
        if not row["correct"] <= row["grounded"] <= row["valid"] <= row["completed"] <= row["case_count"]:
            raise ValueError("Inconsistent checkpoint counts")
        if row["critical_accepts"] > row["valid"] - row["correct"]:
            raise ValueError("Inconsistent critical accepts")
        case = row["current_case"]
        if row["state"] == "running":
            if (row["completed"] >= row["case_count"] or type(case) is not str
                    or not re.fullmatch(r"sem-0(?:0[1-9]|1[0-9]|2[0-4])", case)):
                raise ValueError("Invalid current case")
        elif case is not None or (row["state"] == "completed"
                                   and row["completed"] != row["case_count"]):
            raise ValueError("Invalid terminal checkpoint")
        # Preserve original timestamp even when stale. Never imply new activity.
        return dict(row)
    except Exception as exc:
        logger.warning("QC checkpoint rejected (%s)", type(exc).__name__)
        return None


def read_qc_exam(path, now):
    try:
        with Path(path).open("rb") as stream:
            raw = stream.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise ValueError("QC checkpoint too large")
        return validate_qc_exam(json.loads(raw), now)
    except FileNotFoundError:
        return None
    except Exception as exc:
        logger.warning("QC checkpoint unavailable (%s)", type(exc).__name__)
        return None
