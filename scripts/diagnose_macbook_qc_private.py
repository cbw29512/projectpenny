"""MacBook-local diagnostic only; never commissions a reviewer or changes a task."""
import argparse
from dataclasses import replace
import json
import logging
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from penny.qc.adapter_config import AdapterConfig
from penny.qc.common import digest
from penny.qc.semantic_exam_suites import SUITES
from penny.qc.semantic_report import verify_report
from qc_private_acceptance_cases import load_cases
from run_qc_private_acceptance import run
from verify_qc_private_acceptance import verify

logger = logging.getLogger(__name__)


def diagnose(config, *, public_report, public_sha256, cases_path, case_sha256,
             output=None, report=None):
    """Reuse frozen case validation and scoring, with no deployment authority."""
    try:
        if (output is None) == (report is None):
            raise ValueError("Select a new diagnostic or offline verification")
        # The independently reviewed public report must bind these exact settings.
        # Preserve the previously qualified public settings. A larger private
        # prompt allowance is explicit and bound by the representative report;
        # the model, context, sampling, reasoning and token budgets are identical.
        public_config = replace(config, max_prompt_bytes=4000)
        public = verify_report(public_report, public_config, suite=SUITES[1])
        if public["report_sha256"] != digest(public_sha256, "public report digest"):
            raise ValueError("Public diagnostic report differs from reviewed bytes")
        cases, packet_sha = load_cases(cases_path, case_sha256, config)
        if output is not None:
            # Existing runner checks sole residency and retains every failure.
            if run(config, cases, output, packet_sha) != 0:
                raise ValueError("Representative diagnostic did not pass")
        return verify(output if output is not None else report, config, cases,
                      packet_sha, ROOT / "penny/qc")
    except Exception as exc:
        logger.warning("MacBook representative diagnostic stopped (%s)", type(exc).__name__)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("model", "digest", "public-report", "public-sha256", "cases", "case-sha256"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--context", type=int, required=True)
    parser.add_argument("--representative-prompt-bytes", type=int, required=True,
                        choices=(4000, 8192, 16384),
                        help="Explicit private diagnostic allowance, not a production setting")
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--output")
    target.add_argument("--verify")
    args = parser.parse_args()
    try:
        # This candidate matches the public MacBook default-thinking diagnostic.
        # Other settings need their own explicit, independently reviewed exam.
        if sys.platform != "darwin":
            raise ValueError("Run on MacBook")
        os.umask(0o077)
        config = AdapterConfig(args.model, args.digest, args.context, None,
                               args.representative_prompt_bytes, 2048, 2097152, 300)
        evidence = diagnose(config, public_report=args.public_report,
                            public_sha256=args.public_sha256, cases_path=args.cases,
                            case_sha256=args.case_sha256, output=args.output,
                            report=args.verify)
        print(json.dumps(evidence, indent=2))
        return 0
    except Exception as exc:
        logger.error("Local QC diagnostic refused (%s)", type(exc).__name__)
        return 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
