"""Strict draft-choice contract; a producer recommendation is not owner QC."""
import json
import logging

from penny.qc.ollama_transport import strict_json
from scripts.select_print_draft import build_selection

logger = logging.getLogger(__name__)
MODEL = "gemma4:31b-it-q8_0"
CONTEXT = 8192
OUTPUT_TOKENS = 1024
FORMAT = {
    "type": "object", "additionalProperties": False,
    "required": ["decision", "candidate", "reason"],
    "properties": {"decision": {"enum": ["select", "reject", "blocked"]},
                   "candidate": {"type": "integer", "minimum": 0, "maximum": 2},
                   "reason": {"type": "string", "minLength": 1, "maxLength": 1000}}
}


def parse_reply(reply, count):
    try:
        if count not in (1, 2) or reply.get("model") != MODEL or reply.get("done") is not True or reply.get("done_reason") != "stop":
            raise ValueError("Incomplete or wrong-model draft observation")
        msg = reply["message"]
        if msg.get("role") != "assistant" or msg.get("tool_calls"):
            raise ValueError("Unexpected draft message")
        row = strict_json(msg["content"])
        if type(row) is not dict or set(row) != set(FORMAT["required"]):
            raise ValueError("Unexpected draft choice fields")
        decision, index, reason = row["decision"], row["candidate"], row["reason"]
        if (decision not in ("select", "reject", "blocked") or type(index) is not int
                or type(reason) is not str or not reason.strip() or len(reason) > 1000
                or (decision == "select" and not 1 <= index <= count)
                or (decision != "select" and index != 0)):
            raise ValueError("Invalid candidate decision")
        return row
    except Exception:
        logger.exception("Draft observation rejected")
        raise


def reconcile(evidence, observations):
    """Produce exact choices only when every asset has a selected image."""
    try:
        if evidence.get("integrity_pass") is not True:
            raise ValueError("Candidate integrity not established")
        groups = {}
        for candidate in evidence["candidates"]:
            groups.setdefault(candidate["asset"], []).append(candidate["sha256"])
        if not groups or list(groups) != [r["asset"] for r in observations]:
            raise ValueError("Missing, duplicate or out-of-order observations")
        choices, repair, blocked = [], [], []
        for row in observations:
            asset = row["asset"]
            hashes = groups[asset]
            if row["candidate_sha256"] != hashes:
                raise ValueError("Observation refers to different artwork")
            choice = parse_reply({"model": MODEL, "done": True, "done_reason": "stop",
                                 "message": {"role": "assistant", "content":
                                 json.dumps(row["observation"])}}, len(hashes))
            if choice["decision"] == "select":
                choices.append({"asset": asset, "sha256": hashes[choice["candidate"] - 1]})
            elif choice["decision"] == "reject" and len(hashes) == 1:
                repair.append(asset)
            else:
                blocked.append(asset)
        result = {"repair_assets": repair, "blocked_assets": blocked, "choices": None}
        if not repair and not blocked:
            result["choices"] = {"schema": "penny.print-draft-choices/v1",
                                 "job_sha256": evidence["job_sha256"],
                                 "report_sha256": evidence["report_sha256"],
                                 "choices": choices}
            build_selection(evidence, result["choices"])
        return result
    except Exception:
        logger.exception("Draft choices could not be reconciled")
        raise
