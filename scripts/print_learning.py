"""Bounded, explicitly scoped learning from existing private print run records."""
from hashlib import sha256
import json
import logging

from scripts.print_feedback import load_run, read_feedback, pdf_identity

logger = logging.getLogger(__name__)
MAX_PREDECESSORS = 4
MAX_CONTEXT_BYTES = 4000


def scope(job, kind, checkpoint, model_digest, versions):
    # Match format and style/geometry as well as the actual local model stack.
    # A different story is expected; do not match on title or character IDs.
    layout = job["layout"]
    profile = {k: layout[k] for k in ("style", "trim_width_mils", "trim_height_mils", "margin_mils")}
    return {"kind": kind, "checkpoint": checkpoint, "model_digest": model_digest,
            "tools": versions, "layout_sha256": sha256(json.dumps(
                profile, sort_keys=True, ensure_ascii=False).encode()).hexdigest()}


def collect(predecessors, current_scope, current_job_hash):
    """Read only owner-supplied prior run paths, never scan the entire disk."""
    try:
        if (type(predecessors) not in (list, tuple) or len(predecessors) > MAX_PREDECESSORS
                or len(set(map(str, predecessors))) != len(predecessors)):
            raise ValueError("Require up to four distinct explicit prior runs")
        lessons, seen = [], set()
        for path in predecessors:
            root, assignment, result, digest = load_run(path)
            if (digest in seen or assignment.get("job_sha256") == current_job_hash
                    or assignment.get("learning_scope") != current_scope):
                raise ValueError("Duplicate, same-job or incompatible learning source")
            seen.add(digest)
            metrics = result["learning"]
            if (metrics["technical_outcome"] != result["state"]
                    or metrics["owner_quality_outcome"] != "unknown"
                    or any(metrics.get(k) != current_scope[k]
                           for k in ("kind", "checkpoint", "model_digest", "tools"))):
                raise ValueError("Historical outcome identity differs")
            if result["state"] == "awaiting_owner":
                pdf_identity(root, result)
            feedback = read_feedback(root, result, digest)
            lessons.append({
                "result_sha256": digest, "technical_outcome": result["state"],
                "first_pass_selected_assets": metrics["first_pass_selected_assets"],
                "initial_rejected_count": len(metrics["initial_rejected_assets"]),
                "initial_uncertain_count": len(metrics["initial_uncertain_assets"]),
                "alternate_renders": result["alternate_renders"],
                "elapsed_seconds": result["elapsed_seconds"],
                "reported_owner_feedback": None if feedback is None else {
                    "decision": feedback["decision"], "note": feedback["note"],
                    "source": feedback["source"]},
            })
        encode(lessons)
        return lessons
    except Exception:
        logger.exception("Prior production learning refused")
        raise


def encode(lessons):
    """Strict prompt budget. Never silently truncate an owner's feedback."""
    try:
        if type(lessons) is not list or len(lessons) > MAX_PREDECESSORS:
            raise ValueError("Invalid learning context")
        raw = json.dumps(lessons, sort_keys=True, ensure_ascii=False, allow_nan=False)
        if len(raw.encode("utf-8")) > MAX_CONTEXT_BYTES:
            raise ValueError("Learning context exceeds budget; select fewer prior runs")
        return raw
    except Exception:
        logger.exception("Learning context rejected")
        raise
