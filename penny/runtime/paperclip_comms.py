"""Read-only Paperclip communications qualification; run on the Paperclip host."""
import argparse
import hashlib
import json
import logging
from pathlib import Path
import sys
from urllib.request import urlopen
from uuid import UUID

LOG = logging.getLogger(__name__)
BASE = "http://127.0.0.1:3100/api"


def evaluate(agent, run, expected, approved_digest, actual_digest):
    """Derive independent gates; missing evidence never passes."""
    config = agent.get("adapterConfig") or {}
    heartbeat = (agent.get("runtimeConfig") or {}).get("heartbeat") or {}
    result = run.get("resultJson") or {}
    answer = result.get("result")
    # Require successful execution AND the exact saved answer, not a log substring.
    return {
        "local_configuration": agent.get("adapterType") == "hermes_local"
        and config.get("model") == "penny:latest"
        and config.get("provider") == "custom",
        "quiet_configuration": config.get("quiet") is True,
        "single_slot_manual_dispatch": heartbeat.get("enabled") is False
        and heartbeat.get("wakeOnDemand") is True
        and heartbeat.get("maxConcurrentRuns") == 1,
        "successful_execution": run.get("status") == "succeeded"
        and run.get("exitCode") == 0,
        "exact_saved_response": isinstance(answer, str)
        and answer.strip() == expected,
        "approved_instruction_bytes": bool(approved_digest)
        and actual_digest == approved_digest,
    }


def get(path):
    # Loopback only: do not send private runtime data to remote services.
    with urlopen(BASE + path, timeout=15) as response:
        return json.load(response)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--agent-id", type=UUID, required=True)
    parser.add_argument("--run-id", type=UUID, required=True)
    parser.add_argument("--expected", default="PENNY-COMMS-PASS")
    parser.add_argument("--approved-instructions", type=Path,
                        help="Owner-approved complete instruction file, not the live file")
    args = parser.parse_args()
    try:
        agent = get(f"/agents/{args.agent_id}")
        run = get(f"/heartbeat-runs/{args.run_id}")
        if str(run.get("agentId")) != str(args.agent_id):
            raise ValueError("Run ownership not established")
        live = Path(agent["adapterConfig"]["instructionsFilePath"])
        actual = hashlib.sha256(live.read_bytes()).hexdigest()
        approved = None
        if args.approved_instructions:
            if live.resolve() == args.approved_instructions.resolve():
                raise ValueError("Approved reference must be independent of live file")
            approved = hashlib.sha256(args.approved_instructions.read_bytes()).hexdigest()
        gates = evaluate(agent, run, args.expected, approved, actual)
        # Do not print prompts, answers, configuration secrets or instruction text.
        print(json.dumps({"gates": gates, "instruction_sha256": actual,
                          "ui_delivery": "not_checked",
                          "runtime_provider": "not_checked",
                          "production_authorized": False}, indent=2))
        return 0 if all(gates.values()) else 1
    except Exception as exc:
        LOG.error("Read-only qualification stopped (%s)", type(exc).__name__)
        return 2


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    sys.exit(main())
