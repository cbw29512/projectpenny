"""Reuse only exact unchanged selected images from a completed prior vision batch."""
import logging
from pathlib import Path

from scripts.print_choice_contract import MODEL, CONTEXT, OUTPUT_TOKENS, parse_reply
from scripts.print_story_contract import read_record

logger = logging.getLogger(__name__)


def reusable(prior, source_report_hash, job_hash, model_digest, instructions, groups, *, history=None):
    """The repaired artwork must name the preceding report as its parent."""
    try:
        root = Path(prior).resolve(strict=True)
        assignment, _ = read_record(root / "assignment.json")
        result, _ = read_record(root / "result.json")
        identity = {"model": MODEL, "digest": model_digest, "job_sha256": job_hash,
                    "report_sha256": source_report_hash, "owner_approved": False}
        if (assignment.get("schema") != "penny.print-choice-run/v1"
                or result.get("schema") != "penny.print-choice-result/v1"
                or not source_report_hash
                or any(record.get(k) != v for record in (assignment, result)
                       for k, v in identity.items())
                or assignment.get("context") != CONTEXT
                or assignment.get("instructions") != instructions
                or assignment.get("history", []) != (history or [])):
            raise ValueError("Prior vision batch identity differs")
        reused = {}
        for index, (asset, candidates) in enumerate(groups.items(), 1):
            row, _ = read_record(root / f"{index:03d}-observation.json")
            raw, _ = read_record(root / f"{index:03d}-response.json")
            hashes = row["candidate_sha256"]
            if row["asset"] != asset or type(hashes) is not list or len(hashes) not in (1, 2):
                raise ValueError("Prior observation inventory differs")
            observation = parse_reply(raw, len(hashes))
            counts = [raw.get("prompt_eval_count"), raw.get("eval_count")]
            if (observation != row["observation"] or any(type(n) is not int or n < 0 for n in counts)
                    or sum(counts) > CONTEXT or counts[1] > OUTPUT_TOKENS):
                raise ValueError("Prior observation evidence invalid")
            # A prior rejection or changed candidate inventory always gets
            # fresh inference. Only exact selected candidates are reusable.
            if (observation["decision"] == "select"
                    and hashes == [item["sha256"] for item in candidates]):
                reused[asset] = ({**row, "reused_from_report_sha256": source_report_hash}, raw)
        return reused
    except Exception:
        logger.exception("Prior visual choices cannot be reused")
        raise
