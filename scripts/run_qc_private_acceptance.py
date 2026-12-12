#!/usr/bin/env python3
"""Owner-only representative examination, using the frozen production inspector."""
import argparse
from dataclasses import asdict
from hashlib import sha256
import json
import logging
import os
from pathlib import Path
import sys
from time import monotonic

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from penny.qc.common import canonical_sha256
from penny.qc.exam_runner import emit
from penny.qc.semantic_adapter import SemanticAdapter, SYSTEM
from penny.qc.semantic_exam import score, summarize, schema_fingerprint
from penny.qc.staged_semantic_exam import staged_config, exclusive_transport
from penny.qc.activation_gate import runtime_fingerprint
from penny.qc.semantic_report import verify_report
from penny.qc.semantic_exam_suites import SUITES
from qc_private_acceptance_cases import load_cases

logger = logging.getLogger(__name__)
QUALIFIED_REPORT = "622f8af87005a91599c9cb66199c50320f30d62b6df7d576f5d56f11be52ebb4"


def run(config, cases, output, packet_sha, *, transport=None):
    """Retain every case, including failures. No retry or production authority."""
    adapter = SemanticAdapter(config, exclusive_residency=True) if transport is None else SemanticAdapter(
        config, transport, exclusive_residency=True)
    rows = []
    with Path(output).open("x", encoding="utf-8") as stream:
        emit(stream, {"event": "start", "schema": "penny.qc-private-result/v1",
                      "packet_sha256": packet_sha, "config": asdict(config),
                      "prompt_sha256": canonical_sha256(SYSTEM),
                      "schema_sha256": schema_fingerprint(cases),
                      "runtime_sha256": runtime_fingerprint(Path(__file__).resolve().parents[1]/"penny/qc"),
                      "count": len(cases), "production_authorized": False})
        adapter._check_resident()
        for case in cases:
            started = monotonic()
            try:
                result = adapter.inspect(case.criterion, case.artifact.encode("utf-8"))
                row = score(case, result)
                row.update(prompt_tokens=result["prompt_eval_count"], output_tokens=result["eval_count"])
            except (ValueError, TypeError, KeyError, AttributeError, UnicodeError) as exc:
                logger.warning("Private inspection rejected (%s)", type(exc).__name__)
                row = {"valid": False, "grounded": False, "correct": False,
                       "critical_accept": False, "status": None, "error": type(exc).__name__}
                adapter._check_resident()
            row.update(case_id=case.case_id, expected=case.status, expected_line=case.line,
                       category=case.category, elapsed_seconds=round(monotonic()-started, 3))
            rows.append(row)
            emit(stream, {"event": "case", **row})
            print(case.case_id + (": PASS" if row["correct"] else ": FAIL"), flush=True)
        adapter._check_resident()
        final = summarize(rows, len(cases))
        # A public diagnostic threshold is not independent acceptance authority.
        final["all_cases_correct"] = final["correct"] == len(cases)
        final["production_authorized"] = False
        final["independent_owner_review_required"] = True
        emit(stream, {"event": "summary", **final})
        print(json.dumps(final, indent=2))
        return 0 if final["all_cases_correct"] and final["diagnostic_gate_pass"] else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("config", "credential", "public-report", "cases", "case-sha256", "output"):
        parser.add_argument("--" + name, required=True)
    args = parser.parse_args()
    try:
        os.umask(0o077)
        config = staged_config(args.config, args.credential)
        public = verify_report(args.public_report, config, suite=SUITES[1])
        if public["report_sha256"] != QUALIFIED_REPORT:
            raise ValueError("Exact frozen public report required")
        cases, packet_sha = load_cases(args.cases, args.case_sha256, config)
        rc = run(config, cases, args.output, packet_sha, transport=exclusive_transport(config))
        print("Private diagnostic only; independent owner review required.")
        return rc
    except Exception as exc:
        logger.error("Private acceptance stopped (%s)", type(exc).__name__)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
