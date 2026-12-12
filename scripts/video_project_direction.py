"""Resolve project-specific creative direction without changing original plan bytes."""
from hashlib import sha256
import json
import logging
from pathlib import Path

logger = logging.getLogger(__name__)


def bounded_text(value, name, *, empty=False):
    if (not isinstance(value, str) or len(value) > 2000
            or (not empty and not value.strip())):
        raise ValueError(f"Invalid {name}")
    return value


def direction(plan, path, raw):
    try:
        if plan["schema"] == "penny.opening-shot-plan/v1":
            # Legacy pilot direction is external data. Bind it to exact old plan bytes.
            sidecar = Path(path).with_suffix(".direction.json")
            with sidecar.open("rb") as src:
                payload = src.read(65537)
            if len(payload) > 65536:
                raise ValueError("Oversized project direction")
            spec = json.loads(payload)
            if (spec["schema"] != "penny.project-direction/v1"
                    or spec["plan_sha256"] != sha256(raw).hexdigest()
                    or [s["id"] for s in spec["shots"]] != [s["id"] for s in plan["shots"]]):
                raise ValueError("Direction does not match legacy plan")
            for shot, extra in zip(plan["shots"], spec["shots"]):
                for field in ("character_visible", "subject_motion", "correction"):
                    shot[field] = extra[field]
            plan["anchor_shot"] = spec["anchor_shot"]
            plan["continuity"] = spec["continuity"]
            plan["direction_sha256"] = sha256(payload).hexdigest()
        elif plan["schema"] == "penny.video-shot-plan/v2":
            # New projects carry all creative direction directly in their hashed plan.
            plan["direction_sha256"] = sha256(raw).hexdigest()
        else:
            raise ValueError("Unknown project schema")
        bounded_text(plan["continuity"], "continuity")
        ids = [s["id"] for s in plan["shots"]]
        if plan["anchor_shot"] not in ids:
            raise ValueError("Missing project character anchor")
        for shot in plan["shots"]:
            if type(shot["character_visible"]) is not bool:
                raise ValueError("Character visibility must be explicit")
            bounded_text(shot["subject_motion"], "subject motion")
            bounded_text(shot["correction"], "shot correction", empty=True)
            if shot["correction"] and (not shot["character_visible"]
                                        or shot["id"] == plan["anchor_shot"]):
                raise ValueError("Reference correction requires a non-anchor character shot")
        anchor = next(s for s in plan["shots"] if s["id"] == plan["anchor_shot"])
        if not anchor["character_visible"]:
            raise ValueError("Character anchor must depict the character")
        return plan
    except Exception:
        logger.exception("Project creative direction rejected")
        raise


def targets(plan):
    """Every non-anchor character shot must be reference-conditioned."""
    return tuple(s["id"] for s in plan["shots"]
                 if s["character_visible"] and s["id"] != plan["anchor_shot"])
