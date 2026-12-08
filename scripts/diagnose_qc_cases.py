"""Owner-run targeted diagnostics on public synthetic fixtures only.

Use the existing adapter, parser, scoring and residency guard. Capture final
answer content (not hidden reasoning) before strict parsing to diagnose a
rejection. This output is deliberately not a qualification report.
"""
import argparse
from dataclasses import asdict, replace
import json
import logging
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from penny.qc.common import canonical_sha256
from penny.qc.semantic_adapter import SemanticAdapter, SYSTEM
from penny.qc.semantic_exam import score
from penny.qc.semantic_exam_suites import SUITES, select_fixtures
from penny.qc.staged_semantic_exam import staged_config, exclusive_transport
from penny.qc.ollama_transport import local_request

logger = logging.getLogger(__name__)
CASE_IDS = ("qc-005", "qc-006", "qc-015", "qc-016", "qc-035", "qc-036",
            "qc-041", "qc-081", "qc-091")
LEVELS = ("medium", "high")


def compare(config, *, transport=local_request):
    """Yield diagnostic rows; a rejected answer remains rejected."""
    cases = {case.case_id: case for case in select_fixtures(SUITES[1])}
    if config.think != "medium" or config.model != "gpt-oss:20b":
        raise ValueError("Expected existing GPT-OSS medium configuration")
    for level in LEVELS:
        cfg = replace(config, think=level)
        guarded = exclusive_transport(cfg, transport)
        for case_id in CASE_IDS:
            case = cases[case_id]
            captured = {}

            def capture(path, payload=None, **kwargs):
                reply = guarded(path, payload, **kwargs)
                if path == "/api/chat":
                    message = reply.get("message")
                    raw = message.get("content") if type(message) is dict else None
                    # Only final answer for the built-in synthetic fixture.
                    # Never expose thinking, headers, credentials or arbitrary artifacts.
                    captured["answer"] = raw if type(raw) is str and len(raw.encode("utf-8")) <= 8192 else None
                return reply

            adapter = SemanticAdapter(cfg, capture, exclusive_residency=True)
            try:
                result = score(case, adapter.inspect(case.criterion, case.artifact.encode("utf-8")))
            except (ValueError, TypeError, KeyError, AttributeError, UnicodeError) as exc:
                logger.warning("Synthetic diagnostic rejected %s (%s)", case_id, type(exc).__name__)
                # A dependency loss must abort, not be counted as a model error.
                adapter._check_resident()
                result = {"valid": False, "correct": False, "grounded": False,
                          "error": type(exc).__name__}
            yield {"schema": "penny.qc-targeted-diagnostic/v1",
                   "case_id": case_id, "reasoning": level,
                   "criterion": case.criterion, "source": case.artifact,
                   "expected_status": case.status, "expected_line": case.line,
                   "result": result, "raw_final_answer": captured.get("answer"),
                   "production_authorized": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True)
    parser.add_argument("--credential", required=True)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        config = staged_config(args.config, args.credential)
        os.umask(0o077)
        with args.output.open("x", encoding="utf-8") as stream:
            header = {"schema": "penny.qc-targeted-diagnostic/v1",
                      "config": asdict(config), "prompt_sha256": canonical_sha256(SYSTEM),
                      "qualification_report": False}
            stream.write(json.dumps(header, sort_keys=True) + "\n")
            for row in compare(config):
                line = json.dumps(row, ensure_ascii=True, sort_keys=True)
                stream.write(line + "\n")
                stream.flush()
                print(line, flush=True)
        return 0
    except Exception as exc:
        logger.error("Targeted synthetic diagnostic stopped (%s)", type(exc).__name__)
        return 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
