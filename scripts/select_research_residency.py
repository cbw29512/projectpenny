"""Owner maintenance helper; caller holds Research admission during config update."""
import argparse
import json
import logging
import os
from pathlib import Path
import pwd
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT/"scripts"))

from penny.qc.adapter_config import AdapterConfig
from penny.qc.ollama_transport import strict_json
from qualify_research_candidate import check_gpu
from research_trial_residency import TrialResidency

logger = logging.getLogger(__name__)
OLD = ("penny-research:9b-64k",
       "0030bfd1336538115cf8b137f77de7c11dab36974ec47ebe4638e12ab322b3db", False)
NEW = ("gpt-oss:20b",
       "f38aa0c53da5f8c49d08c43a99df24ff53167fe68e24664a7777288e7656fdfe", "low")


def read_config(path, expected):
    cfg = AdapterConfig(**strict_json(Path(path).read_bytes()))
    if (cfg.model, cfg.model_digest, cfg.think) != expected:
        raise ValueError("Unexpected model selection identity")
    if (cfg.context, cfg.max_prompt_bytes, cfg.max_output_tokens,
            cfg.max_response_bytes, cfg.timeout_seconds, cfg.temperature) != (
            65536, 20000, 4096, 2097152, 300, 0.0):
        raise ValueError("Model selection budgets differ")
    return cfg


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--previous", required=True)
    parser.add_argument("--selected", required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--restore", action="store_true")
    mode.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    try:
        if sys.platform != "linux" or pwd.getpwuid(os.getuid()).pw_name != "penny-research-link":
            raise ValueError("Run as the dedicated Research account")
        previous = read_config(args.previous, OLD)
        selected = read_config(args.selected, NEW)
        trial = TrialResidency()
        if args.verify:
            row = trial.check(selected)
            check_gpu(row)
        elif args.restore:
            trial.restore(previous, selected)
            row = trial.check(previous)
        else:
            row = trial.select(previous, selected, accept=check_gpu)
        print("RESIDENT:", json.dumps(row), flush=True)
        return 0
    except Exception:
        logger.exception("Research model selection stopped")
        return 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
