"""Recompute a complete public-fixture diagnostic from a trusted private report.

A matching report is consistency evidence, not proof of actual execution.
The owner must protect its origin and separately approve production authority.
"""
from dataclasses import asdict
from hashlib import sha256
import logging
import math
from pathlib import Path

from .adapter_config import AdapterConfig
from .common import canonical_bytes, canonical_sha256, exact_object
from .ollama_transport import strict_json
from .semantic_adapter import SYSTEM
from .semantic_exam import score, summarize, schema_fingerprint
from .semantic_exam_suites import SUITES, select_fixtures
from .semantic_response import parse_observation

logger = logging.getLogger(__name__)
MAX_REPORT_BYTES = 1024 * 1024


def same(actual, expected):
    # Canonical JSON comparison distinguishes booleans from integers.
    return canonical_bytes(actual) == canonical_bytes(expected)


def verify_report(path, config, *, suite=SUITES[0]):
    """Require exact settings, current fixtures, ordered cases and recomputed pass."""
    try:
        if not isinstance(config, AdapterConfig):
            raise ValueError("Explicit staged model settings required")
        with Path(path).open("rb") as stream:
            raw = stream.read(MAX_REPORT_BYTES + 1)
        if not raw or len(raw) > MAX_REPORT_BYTES or not raw.endswith(b"\n"):
            raise ValueError("Missing, incomplete or oversized report")
        rows = [strict_json(line) for line in raw.decode("utf-8").splitlines()]
        fixtures = select_fixtures(suite)
        header = {"event": "start", "suite": suite,
                  "config": asdict(config), "prompt_sha256": canonical_sha256(SYSTEM),
                  "schema_sha256": schema_fingerprint(fixtures),
                  "fixtures_sha256": canonical_sha256([asdict(c) for c in fixtures]),
                  "count": len(fixtures)}
        if len(rows) != len(fixtures) + 2 or not same(rows[0], header):
            raise ValueError("Incomplete or mismatched diagnostic identity")
        checked = []
        for case, row in zip(fixtures, rows[1:-1]):
            # A valid passing diagnostic cannot contain an invalid response.
            exact_object(row, ("event", "valid", "grounded", "correct", "critical_accept",
                "expected", "category", "status", "line", "quote", "reason",
                "prompt_tokens", "output_tokens", "case_id", "expected_line",
                "elapsed_seconds"), "semantic diagnostic case")
            identity = {"event": "case", "case_id": case.case_id,
                        "category": case.category, "expected": case.status,
                        "expected_line": case.line}
            if any(not same(row[k], v) for k, v in identity.items()):
                raise ValueError("Duplicate, out-of-order or mismatched diagnostic case")
            observation = parse_observation(
                canonical_bytes({k: row[k] for k in ("status", "line", "quote", "reason")}).decode(),
                case.artifact.splitlines())
            derived = score(case, {"observation": observation})
            if any(not same(row[k], v) for k, v in derived.items()):
                raise ValueError("Claimed case score differs from actual evidence")
            p, o, seconds = row["prompt_tokens"], row["output_tokens"], row["elapsed_seconds"]
            if (type(p) is not int or type(o) is not int or p < 0 or o < 0
                    or o > config.max_output_tokens or p + o > config.context
                    or type(seconds) not in (int, float) or not math.isfinite(seconds)
                    or seconds < 0):
                raise ValueError("Invalid recorded diagnostic budgets")
            checked.append(derived)
        summary = summarize(checked, len(fixtures))
        if not same(rows[-1], {"event": "summary", **summary}):
            raise ValueError("Diagnostic summary differs from recomputed result")
        if not summary["diagnostic_gate_pass"]:
            raise ValueError("Semantic diagnostic did not pass")
        return {"report_sha256": sha256(raw).hexdigest(), "summary": summary,
                "suite": suite, "production_authorized": False}
    except Exception as exc:
        logger.warning("Semantic diagnostic report rejected (%s)", type(exc).__name__)
        raise
