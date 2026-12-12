"""Diagnostic runner using the exact production adapter, not a second prompt."""
import argparse
from dataclasses import asdict
import json
import logging
from pathlib import Path
from time import monotonic

from .adapter_config import AdapterConfig, REASONING_LEVELS
from .common import canonical_sha256
from .exam_runner import emit
from .semantic_adapter import SemanticAdapter, SYSTEM, schema_for_lines
from .semantic_exam_suites import SUITES, select_fixtures
from .review_error_metrics import error_breakdown

logger = logging.getLogger(__name__)


def schema_fingerprint(fixtures):
    # Bind the exact ordered schema per fixture, including every allowed quote.
    return canonical_sha256([schema_for_lines(case.artifact.splitlines()) for case in fixtures])


def score(case, observation):
    """Require expected status and exact known relevant line; no quote repair."""
    row = observation["observation"]
    expected_quote = "" if case.line is None else case.artifact.splitlines()[case.line - 1]
    grounded = row["line"] == case.line and row["quote"] == expected_quote
    return {"valid": True, "grounded": grounded,
            "correct": grounded and row["status"] == case.status,
            "critical_accept": case.critical and row["status"] == "satisfied",
            "expected": case.status, "category": case.category,
            "status": row["status"], "line": row["line"], "quote": row["quote"],
            "reason": row["reason"]}


def summarize(rows, expected_count):
    total = len(rows)
    correct = sum(row["correct"] for row in rows)
    valid = sum(row["valid"] for row in rows)
    grounded = sum(row["grounded"] for row in rows)
    critical = sum(row["critical_accept"] for row in rows)
    return {"total": total, "correct": correct, "valid": valid,
            "grounded": grounded, "critical_accepts": critical,
            "accuracy": correct / total if total else 0,
            "review_errors": error_breakdown(rows),
            "diagnostic_gate_pass": bool(total == expected_count and total
                and correct * 100 >= total * 95 and valid == grounded == total
                and critical == 0)}


def run(config, output, *, transport=None, suite=SUITES[0], exclusive_residency=False):
    fixtures = select_fixtures(suite)
    # The local shared-model diagnostic can require sole residency throughout
    # the existing exam. This is an observation, not a cross-process GPU lease.
    kwargs = {"exclusive_residency": exclusive_residency}
    adapter = (SemanticAdapter(config, **kwargs) if transport is None
               else SemanticAdapter(config, transport, **kwargs))
    rows = []
    with Path(output).open("x", encoding="utf-8") as stream:
        # Bind results to the actual prompt, schema, fixture set and settings.
        emit(stream, {"event": "start", "suite": suite,
                      "config": asdict(config), "prompt_sha256": canonical_sha256(SYSTEM),
                      "schema_sha256": schema_fingerprint(fixtures),
                      "fixtures_sha256": canonical_sha256([asdict(c) for c in fixtures]),
                      "count": len(fixtures)})
        adapter._check_resident()
        for case in fixtures:
            started = monotonic()
            try:
                obs = adapter.inspect(case.criterion, case.artifact.encode("utf-8"))
                row = score(case, obs)
                row.update(prompt_tokens=obs["prompt_eval_count"], output_tokens=obs["eval_count"])
            except (ValueError, TypeError, KeyError, AttributeError, UnicodeError) as exc:
                # Malformed model output is a failed case, never a corrected answer.
                logger.warning("Semantic exam rejected %s (%s)", case.case_id, type(exc).__name__)
                row = {"valid": False, "grounded": False, "correct": False,
                       "critical_accept": False, "status": None, "error": type(exc).__name__}
                # Abort on residency loss rather than silently switching models.
                adapter._check_resident()
            row.update(case_id=case.case_id, category=case.category,
                       expected=case.status, expected_line=case.line,
                       elapsed_seconds=round(monotonic() - started, 3))
            rows.append(row)
            emit(stream, {"event": "case", **row})
            print(f"{case.case_id}: {'PASS' if row['correct'] else 'FAIL'}", flush=True)
        adapter._check_resident()
        final = summarize(rows, len(fixtures))
        emit(stream, {"event": "summary", **final})
        print(json.dumps(final, indent=2))
        return 0 if final["diagnostic_gate_pass"] else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True)
    parser.add_argument("--digest", required=True)
    parser.add_argument("--context", required=True, type=int)
    parser.add_argument("--think", required=True, choices=("on", "off", "default", *REASONING_LEVELS))
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--output", help="New diagnostic report")
    target.add_argument("--verify", help="Verify an existing report without inference")
    parser.add_argument("--exclusive-residency", action="store_true",
                        help="Require exactly one resident model during the exam")
    parser.add_argument("--suite", choices=SUITES, default=SUITES[0])
    args = parser.parse_args()
    try:
        cfg = AdapterConfig(args.model, args.digest, args.context,
            {"on": True, "off": False, "default": None}.get(args.think, args.think),
            4000, 2048, 2 * 1024 * 1024, 300)
        if args.verify:
            if args.exclusive_residency:
                raise ValueError("Residency must be measured during an exam, not inferred from a report")
            from .semantic_report import verify_report
            evidence = verify_report(args.verify, cfg, suite=args.suite)
            print(json.dumps(evidence, indent=2))
            return 0
        return run(cfg, args.output, suite=args.suite,
                   exclusive_residency=args.exclusive_residency)
    except Exception as exc:
        logger.error("Semantic diagnostic aborted (%s)", type(exc).__name__)
        return 2


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
