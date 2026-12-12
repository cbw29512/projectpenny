"""One owner-invoked candidate trial; no deployment or task transitions."""
from io import BytesIO
import json
import logging
import os
from pathlib import Path
import pwd
import subprocess
import sys
from tempfile import mkdtemp

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT/"scripts"))

from penny.qc.adapter_config import AdapterConfig
from penny.qc.ollama_transport import strict_json
from penny.runtime.research_entrypoint import admission, deadline, load_config
from penny.runtime.research_inference import ResearchInference
from penny.runtime.research_target import serve_once
from penny.runtime.research_capture import parse_allowlist
from research_trial_residency import TrialResidency
from qualify_research_result import run

logger = logging.getLogger(__name__)


def check_gpu(row):
    if (type(row.get("size")) is not int or row["size"] <= 0
            or type(row.get("size_vram")) is not int
            or row["size_vram"] != row["size"]):
        raise ValueError("Candidate not entirely resident on GPU")


def candidate_config(previous):
    config = AdapterConfig(**strict_json(
        (ROOT/"deployment/research/candidate-gpt-oss-20b.json").read_bytes()))
    # Only model identity and explicit reasoning effort differ from the
    # installed settings. Do not raise the inference/resource budgets.
    for field in ("context", "max_prompt_bytes", "max_output_tokens",
                  "max_response_bytes", "timeout_seconds", "temperature"):
        if getattr(config, field) != getattr(previous, field):
            raise ValueError("Trial budget differs from installed configuration")
    return config


def local_channel(executor, allowed):
    """Exercise the same canonical wire handler, without a new SSH deployment."""
    def send(raw, *, max_response_bytes, timeout):
        output = BytesIO()
        with deadline(timeout):
            serve_once(executor, BytesIO(raw), output, allowed_sources=allowed)
        reply = output.getvalue()
        if not 0 < len(reply) <= max_response_bytes:
            raise ValueError("Trial response exceeds wire budget")
        return reply
    return send


def main():
    try:
        if sys.platform != "linux" or pwd.getpwuid(os.getuid()).pw_name != "penny-research-link":
            raise ValueError("Run as dedicated NucBox Research qualification account")
        os.umask(0o077)
        report = Path(mkdtemp(prefix="penny-research-candidate."))/"result.jsonl"
        print("PRIVATE REPORT:", report, flush=True)
        with admission("/var/lib/penny-research-link"):
            previous = load_config("/opt/penny-research-link/model.json")
            candidate = candidate_config(previous)
            trial = TrialResidency()
            with trial.temporary(previous, candidate) as resident:
                check_gpu(resident)
                print("RESIDENT:", json.dumps(resident), flush=True)
                subprocess.run(["nvidia-smi"], check=True, timeout=15)
                allowed = parse_allowlist(strict_json(
                    (ROOT/"deployment/research/sources.json").read_bytes()))
                try:
                    result = run(candidate, local_channel(ResearchInference(candidate), allowed),
                                 report)
                    print(json.dumps(result, indent=2), flush=True)
                    check_gpu(trial.check(candidate))
                    if result["status"] != "passed":
                        raise RuntimeError("Independent literal-source review failed")
                finally:
                    # Only the diagnostic's own public-source model result and
                    # review are shown; no credentials or business data.
                    if report.is_file():
                        for line in report.read_text().splitlines():
                            row = strict_json(line)
                            if row.get("event") in ("response","review","error"):
                                print(json.dumps(row, ensure_ascii=False), flush=True)
        print("GPT-OSS 20B 64K LOCAL QUALIFICATION: PASS", flush=True)
        return 0
    except Exception:
        logger.exception("Research candidate qualification stopped")
        return 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
