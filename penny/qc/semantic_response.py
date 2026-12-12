"""Validate a single untrusted model observation against exact source lines."""
import logging

from .ollama_transport import strict_json

logger = logging.getLogger(__name__)
MAX_OBSERVATION_BYTES = 2 * 1024 * 1024


def parse_observation(content, lines):
    """Reject invalid shape and quotations; never repair the model output."""
    stage = "response-size-or-type"
    try:
        if type(content) is not str or len(content.encode("utf-8")) > MAX_OBSERVATION_BYTES:
            raise ValueError("Invalid semantic response size or type")
        stage = "invalid-json"
        row = strict_json(content)
        stage = "invalid-field-set"
        if type(row) is not dict or set(row) != {"status", "line", "quote", "reason"}:
            raise ValueError("Invalid semantic observation shape")
        stage = "invalid-status"
        if row["status"] not in ("satisfied", "violated", "blocked"):
            raise ValueError("Invalid semantic observation fields")
        stage = "invalid-quote-or-reason"
        if (type(row["quote"]) is not str
                or type(row["reason"]) is not str
                or not row["reason"].strip() or len(row["reason"]) > 2000):
            raise ValueError("Invalid semantic observation fields")
        if row["status"] == "blocked":
            stage = "blocked-claimed-proof"
            if row["line"] is not None or row["quote"] != "":
                raise ValueError("Blocked observation cannot claim source proof")
        else:
            number = row["line"]
            stage = "invalid-line-number"
            if type(number) is not int or not 1 <= number <= len(lines):
                raise ValueError("Model observation cites nonexistent evidence")
            stage = "nonexact-source-quote"
            if not row["quote"].strip() or lines[number - 1] != row["quote"]:
                raise ValueError("Model observation cites nonexistent evidence")
        return row
    except Exception as exc:
        logger.warning("Invalid semantic response (%s; code=%s)", type(exc).__name__, stage)
        raise


# For large artifacts the model selects a line, rather than duplicating it.
# The host reconstructs the existing evidence contract from immutable bytes.
INDEXED_SCHEMA = {
    "type": "object",
    "properties": {
        "status": {"type": "string", "enum": ["satisfied", "violated", "blocked"]},
        "line": {"type": ["integer", "null"]},
        "reason": {"type": "string"},
    },
    "required": ["status", "line", "reason"],
    "additionalProperties": False,
}


def parse_indexed_observation(content, lines):
    """Validate the new wire shape; materialize the exact source quotation."""
    try:
        if type(content) is not str or len(content.encode("utf-8")) > MAX_OBSERVATION_BYTES:
            raise ValueError("Invalid indexed response size or type")
        row = strict_json(content)
        if type(row) is not dict or set(row) != {"status", "line", "reason"}:
            raise ValueError("Invalid indexed observation shape")
        status, number = row["status"], row["line"]
        if status == "blocked":
            if number is not None:
                raise ValueError("Blocked observation cannot select evidence")
            quote = ""
        elif status in ("satisfied", "violated"):
            if type(number) is not int or not 1 <= number <= len(lines) or not lines[number - 1].strip():
                raise ValueError("Indexed observation cites nonexistent evidence")
            quote = lines[number - 1]
        else:
            raise ValueError("Invalid indexed observation status")
        # Preserve the downstream exact-evidence contract and reason validation.
        import json
        return parse_observation(json.dumps({**row, "quote": quote}, ensure_ascii=False), lines)
    except Exception as exc:
        logger.warning("Indexed semantic observation rejected (%s)", type(exc).__name__)
        raise
