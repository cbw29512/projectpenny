"""Allowlisted read-only dashboard metrics. No task or activation authority."""
import logging
import math
import re

logger = logging.getLogger(__name__)
ROLES = ("penny", "qc", "research")
MAX_SAFE = 2**53 - 1
PASS_REPORT = "622f8af87005a91599c9cb66199c50320f30d62b6df7d576f5d56f11be52ebb4"


def number(value):
    return type(value) is int and 0 <= value <= MAX_SAFE


def validate_agent_usage(row, now, role):
    """One native session/model route, not all calls today or all role usage."""
    try:
        if row is None:
            return None
        fields = {"schema", "role", "source", "model", "sampled_at", "observed_at",
                  "input_tokens", "output_tokens", "api_calls"}
        if type(row) is not dict or set(row) != fields:
            raise ValueError("Unexpected usage fields")
        if (role not in ROLES or row["role"] != role
                or row["schema"] != "penny-agent-usage/v1"
                or row["source"] != "hermes-session-route"):
            raise ValueError("Unexpected role or source")
        if (type(row["model"]) is not str
                or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/@+-]{0,159}", row["model"])):
            raise ValueError("Invalid model identifier")
        if not all(number(row[k]) for k in ("sampled_at", "observed_at", "input_tokens",
                                           "output_tokens", "api_calls")):
            raise ValueError("Invalid token measurement")
        if (not row["observed_at"] <= row["sampled_at"] <= now+2
                or now-row["sampled_at"] > 45 or row["api_calls"] < 1
                or not number(row["input_tokens"] + row["output_tokens"])
                or row["input_tokens"] + row["output_tokens"] == 0):
            raise ValueError("Unavailable or stale measurement")
        return dict(row)
    except Exception as exc:
        logger.warning("Usage display record rejected (%s)", type(exc).__name__)
        return None


def validate_qualification(row):
    """Frozen historical report only. This is not worker readiness."""
    try:
        if row is None:
            return None
        fields = {"schema", "report_sha256", "model", "case_count", "correct", "valid",
                  "grounded", "critical_accepts", "input_tokens", "output_tokens",
                  "case_seconds", "production_authorized"}
        if type(row) is not dict or set(row) != fields:
            raise ValueError("Unexpected qualification fields")
        if (row["schema"] != "penny-qc-qualification/v1"
                or row["report_sha256"] != PASS_REPORT or row["model"] != "gpt-oss:20b"
                or row["production_authorized"] is not False):
            raise ValueError("Unexpected frozen qualification")
        if not all(number(row[k]) for k in ("case_count", "correct", "valid", "grounded",
                                           "critical_accepts", "input_tokens", "output_tokens")):
            raise ValueError("Invalid report counts")
        if (row["case_count"] != 100 or row["correct"] != 100 or row["valid"] != 100
                or row["grounded"] != 100 or row["critical_accepts"] != 0
                or not 0 < row["input_tokens"] + row["output_tokens"] <= 819200
                or row["output_tokens"] > 409600
                or type(row["case_seconds"]) not in (int, float)
                or not math.isfinite(row["case_seconds"]) or row["case_seconds"] < 0):
            raise ValueError("Inconsistent frozen report")
        return dict(row)
    except Exception as exc:
        logger.warning("Qualification display record rejected (%s)", type(exc).__name__)
        return None
