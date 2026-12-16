"""Reconcile exact review evidence and derive bounded render corrections."""
import logging
from pathlib import Path

from scripts.print_story_contract import read_record
from scripts.print_choice_contract import MODEL, CONTEXT, OUTPUT_TOKENS, parse_reply, reconcile

logger = logging.getLogger(__name__)
# These are hypotheses to test, not certified image-generation recipes.
RULES = (
    ("outline", ("shading", "hatching", "stippling", "gray", "black fill", "shadow"),
     "Simple printable contour drawing, pure white interiors, large open regions, sparse background."),
    ("identity", ("character", "antenna", "hand", "robot", "identity", "appearance"),
     "Main subject large and fully visible, all distinctive character features clearly visible."),
    ("scene", ("missing", "scene", "does not show", "neither image", "not watering", "no picket"),
     "One clear action, requested subject and essential props in foreground, uncluttered composition."),
)


def directions(reason):
    """Translate observations to positive rendering hints, not free-form commands."""
    try:
        if type(reason) is not str or not reason.strip() or len(reason) > 1000:
            raise ValueError("Invalid visual finding")
        value = reason.casefold()
        matched = [(key, hint) for key, terms, hint in RULES if any(term in value for term in terms)]
        if not matched:
            matched = [("general", "Clear subject and action, faithfully follow the specified composition.")]
        return {"categories": [key for key, _ in matched],
                "positive": " ".join(hint for _, hint in matched)}
    except Exception:
        logger.exception("Render correction refused")
        raise


def observations(directory, evidence, model_digest):
    """Check exact raw responses, candidate hashes and full review reconciliation."""
    try:
        root = Path(directory)
        assignment, _ = read_record(root / "assignment.json")
        result, _ = read_record(root / "result.json")
        identity = {"job_sha256": evidence["job_sha256"], "report_sha256": evidence["report_sha256"],
                    "model": MODEL, "digest": model_digest, "owner_approved": False}
        if (assignment.get("schema") != "penny.print-choice-run/v1"
                or result.get("schema") != "penny.print-choice-result/v1"
                or any(row.get(k) != v for row in (assignment, result) for k, v in identity.items())
                or assignment.get("context") != CONTEXT):
            raise ValueError("Review identity differs from source artwork")
        groups = {}
        for candidate in evidence["candidates"]:
            groups.setdefault(candidate["asset"], []).append(candidate["sha256"])
        rows = []
        for index, (asset, hashes) in enumerate(groups.items(), 1):
            row, _ = read_record(root / f"{index:03d}-observation.json")
            raw, _ = read_record(root / f"{index:03d}-response.json")
            counts = [raw.get("prompt_eval_count"), raw.get("eval_count")]
            if (row["asset"] != asset or row["candidate_sha256"] != hashes
                    or parse_reply(raw, len(hashes)) != row["observation"]
                    or any(type(n) is not int or n < 0 for n in counts)
                    or sum(counts) > CONTEXT or counts[1] > OUTPUT_TOKENS):
                raise ValueError("Visual finding differs from exact source evidence")
            rows.append(row)
        checked = reconcile(evidence, rows)
        if any(checked[key] != result[key] for key in ("repair_assets", "blocked_assets")):
            raise ValueError("Review summary disagrees with findings")
        return rows, result
    except Exception:
        logger.exception("Visual correction source refused")
        raise


def correction_plan(directory, evidence, model_digest, requested):
    try:
        rows, result = observations(directory, evidence, model_digest)
        if not set(requested).issubset(result["repair_assets"]):
            raise ValueError("Correction must refer to rejected single candidates")
        return {row["asset"]: {"reason": row["observation"]["reason"],
                              **directions(row["observation"]["reason"])}
                for row in rows if row["asset"] in requested}
    except Exception:
        logger.exception("Correction plan rejected")
        raise
