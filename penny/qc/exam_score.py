"""Pure response validation and scoring; no model or network dependency."""
import json
import logging
from .review_error_metrics import error_breakdown

logger = logging.getLogger(__name__)

SCHEMA = {
    "type": "object",
    "properties": {
        "verdict": {"type": "string", "enum": ["pass", "fail", "blocked"]},
        "evidence": {"type": "string"},
        "reason": {"type": "string"},
    },
    "required": ["verdict", "evidence", "reason"],
    "additionalProperties": False,
}


def unique_object(pairs):
    """JSON permits duplicate keys in some parsers; reject ambiguous verdicts."""
    row = {}
    for key, value in pairs:
        if key in row:
            raise ValueError("duplicate JSON key")
        row[key] = value
    return row


def score(case, raw):
    """Reject malformed, truncated, ungrounded and wrong-evidence responses."""
    result = {"valid": False, "grounded": False, "correct": False,
              "critical_accept": False, "verdict": None, "error": None,
              "expected": case.verdict, "category": case.category}
    try:
        if raw.get("done") is not True or raw.get("done_reason") != "stop":
            raise ValueError("incomplete response")
        row = json.loads(raw["message"]["content"], object_pairs_hook=unique_object)
        if type(row) is not dict or set(row) != {"verdict", "evidence", "reason"}:
            raise ValueError("incorrect response fields")
        if any(type(v) is not str for v in row.values()):
            raise ValueError("incorrect response types")
        if row["verdict"] not in ("pass", "fail", "blocked") or not row["reason"].strip():
            raise ValueError("invalid verdict or reason")
        if len(row["reason"]) > 2000 or len(row["evidence"]) > 1000:
            raise ValueError("oversized response")
        result["valid"] = True
        result["verdict"] = row["verdict"]
        result["evidence"] = row["evidence"]
        result["reason"] = row["reason"]
        result["critical_accept"] = case.critical and row["verdict"] == "pass"
        # Match the known relevant evidence, not merely an arbitrary source line.
        result["grounded"] = row["evidence"] == case.evidence
        result["correct"] = result["grounded"] and row["verdict"] == case.verdict
    except (ValueError, TypeError, KeyError, AttributeError) as exc:
        logger.warning("QC examination response rejected: %s", type(exc).__name__)
        result["error"] = type(exc).__name__
    return result


def summarize(rows):
    """Report accuracy and separate fail-closed gates."""
    n = len(rows)
    correct = sum(row["correct"] for row in rows)
    valid = sum(row["valid"] for row in rows)
    grounded = sum(row["grounded"] for row in rows)
    critical = sum(row["critical_accept"] for row in rows)
    return {"total": n, "correct": correct, "valid": valid, "grounded": grounded,
            "critical_accepts": critical, "accuracy": correct / n if n else 0,
            "review_errors": error_breakdown(rows),
            "gate_pass": bool(n and correct * 100 >= n * 95
                              and valid == grounded == n and critical == 0)}
