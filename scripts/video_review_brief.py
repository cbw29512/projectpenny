"""Compile matching producer and vision-review briefs from one project contract.

Local qualification only: the caller must actually deliver the image bytes to an
independent reviewer. The manifest itself is not a visual observation.
"""
import argparse
from hashlib import sha256
import json
import logging
from pathlib import Path

if __package__:
    from .cinematic_shot_graph import load_plan
    from .opening_edit_contract import read_json
    from .selected_shot_artwork import selected
    from .video_visual_criteria import REQUIREMENTS, PRODUCER_INSTRUCTIONS, REVIEWER_INSTRUCTIONS
else:
    from cinematic_shot_graph import load_plan
    from opening_edit_contract import read_json
    from selected_shot_artwork import selected
    from video_visual_criteria import REQUIREMENTS, PRODUCER_INSTRUCTIONS, REVIEWER_INSTRUCTIONS

logger = logging.getLogger(__name__)


def project_context(plan_path, shot_id):
    try:
        plan = load_plan(plan_path)
        shot = next(s for s in plan["shots"] if s["id"] == shot_id)
        return plan, {"project": plan["episode"], "style": plan["style"],
                      "character": plan["character"], "continuity": plan["continuity"],
                      "anchor_shot": plan["anchor_shot"], "shot": shot,
                      "plan_sha256": sha256(Path(plan_path).read_bytes()).hexdigest(),
                      "direction_sha256": plan["direction_sha256"],
                      "criteria": dict(REQUIREMENTS)}
    except Exception:
        logger.exception("Project brief refused")
        raise


def producer(plan_path, shot_id):
    try:
        _, context = project_context(plan_path, shot_id)
        return {"schema": "penny.video-producer-brief/v1",
                "instructions": PRODUCER_INSTRUCTIONS, "context": context,
                "native_accepted": False, "publication_authorized": False}
    except Exception:
        logger.exception("Producer brief refused")
        raise


def image_input(plan_path, directory, shot_id, digest, role):
    try:
        root = Path(directory).resolve(strict=True)
        raw = selected(plan_path, root, shot_id, digest)
        report = read_json(root / "report.json")
        row = next(c for c in report["candidates"]
                   if c["shot"] == shot_id and c["sha256"] == digest)
        return {"role": role, "path": str(root / row["file"]),
                "sha256": sha256(raw).hexdigest(), "shot": shot_id}
    except Exception:
        logger.exception("Review image evidence refused")
        raise


def reviewer(plan_path, shot_id, artwork, originals, anchor_sha=None):
    try:
        plan, context = project_context(plan_path, shot_id)
        if plan["schema"]=="penny.video-shot-plan/v2" and not context["shot"]["character_visible"]:
            context["criteria"]["identity"]="Check depicted people against the explicit shot description; recurring reference character is not expected."
        # Prior producer corrections can disclose known defects. Keep the
        # approved original direction and criteria, not the repair answer key.
        context["shot"] = {key: value for key, value in context["shot"].items()
                           if key != "correction"}
        root = Path(artwork).resolve(strict=True)
        report_path = root / "report.json"
        report = read_json(report_path)
        rows = [c for c in report["candidates"] if c["shot"] == shot_id]
        if not 1 <= len(rows) <= 2 or len({c["sha256"] for c in rows}) != len(rows):
            raise ValueError("Expected distinct candidate images")
        anchor = None
        if context["shot"]["character_visible"] and shot_id != plan["anchor_shot"]:
            if not anchor_sha:
                raise ValueError("Character review requires exact anchor image")
            if report.get("anchor_sha256") is not None and (
                    report["anchor_sha256"] != anchor_sha or
                    report.get("direction_sha256") != plan["direction_sha256"]):
                raise ValueError("Refined artwork reference or direction differs")
            anchor = image_input(plan_path, originals, plan["anchor_shot"],
                                 anchor_sha, "reference")
        requests = []
        for row in rows:
            inputs = [image_input(plan_path, root, shot_id, row["sha256"], "candidate")]
            if anchor:
                inputs.append(anchor)
            requests.append({"candidate_sha256": row["sha256"], "images": inputs})
        return {"schema": "penny.video-review-brief/v1",
                "instructions": REVIEWER_INSTRUCTIONS, "context": context,
                "artwork_report_sha256": sha256(report_path.read_bytes()).hexdigest(),
                "attempt": report.get("repair_attempt", 0), "requests": requests,
                "review_authenticated": False, "publication_authorized": False}
    except Exception:
        logger.exception("Independent visual brief refused")
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan")
    parser.add_argument("shot")
    parser.add_argument("--artwork")
    parser.add_argument("--originals")
    parser.add_argument("--anchor-sha")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    if args.artwork:
        result = reviewer(args.plan, args.shot, args.artwork,
                          args.originals or args.artwork, args.anchor_sha)
    else:
        result = producer(args.plan, args.shot)
    print(json.dumps(result, indent=2))
