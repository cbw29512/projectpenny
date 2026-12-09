#!/usr/bin/env python3
"""Project the verified frozen QC report, including measured historical tokens."""
import argparse
from hashlib import sha256
import json
import logging
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from penny.qc.adapter_config import AdapterConfig
from penny.qc.activation_gate import bounded
from penny.qc.command_metrics_transport import PASS_REPORT, validate_qualification
from penny.qc.ollama_transport import strict_json
from penny.qc.semantic_exam_suites import SUITES
from penny.qc.semantic_report import verify_report

logger = logging.getLogger(__name__)


def project_report(report_path, config_path):
    """Verify the exact same bytes used to calculate the aggregate."""
    try:
        raw = bounded(report_path, 1024*1024)
        if sha256(raw).hexdigest() != PASS_REPORT:
            raise ValueError("Not the frozen passing report")
        config = AdapterConfig(**strict_json(bounded(config_path, 16384))["adapter"])
        with TemporaryDirectory(prefix="qc-display-") as folder:
            snapshot = Path(folder)/"report.jsonl"
            snapshot.write_bytes(raw)
            result = verify_report(snapshot, config, suite=SUITES[1])
        if result["report_sha256"] != PASS_REPORT:
            raise ValueError("Report verification differs")
        rows = [strict_json(line) for line in raw.decode("utf-8").splitlines()]
        cases = rows[1:-1]
        summary = result["summary"]
        projected = {"schema": "penny-qc-qualification/v1", "report_sha256": PASS_REPORT,
                     "model": config.model, "case_count": summary["total"],
                     "correct": summary["correct"], "valid": summary["valid"],
                     "grounded": summary["grounded"], "critical_accepts": summary["critical_accepts"],
                     "input_tokens": sum(row["prompt_tokens"] for row in cases),
                     "output_tokens": sum(row["output_tokens"] for row in cases),
                     "case_seconds": round(sum(row["elapsed_seconds"] for row in cases), 3),
                     "production_authorized": False}
        if validate_qualification(projected) is None:
            raise ValueError("Qualification projection rejected")
        return projected
    except Exception as exc:
        logger.warning("QC report projection stopped (%s)", type(exc).__name__)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", required=True)
    parser.add_argument("--config", required=True)
    args = parser.parse_args()
    try:
        print(json.dumps(project_report(args.report, args.config), allow_nan=False))
        return 0
    except Exception as exc:
        logger.error("Qualification export stopped (%s)", type(exc).__name__)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
