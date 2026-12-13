"""Execute a private reference repair from verified per-shot review data."""
import argparse
import json
import logging
from pathlib import Path

if __package__:
    from .visual_review_contract import decide
    from .opening_edit_contract import read_json
    from .cinematic_shot_graph import load_plan
    from .selected_shot_artwork import selected
    from .refine_character_shot import generate
else:
    from visual_review_contract import decide
    from opening_edit_contract import read_json
    from cinematic_shot_graph import load_plan
    from selected_shot_artwork import selected
    from refine_character_shot import generate

logger = logging.getLogger(__name__)


def repair(plan_path, originals, reviewed, review, anchor_sha, model, comfy, output):
    try:
        decision = decide(plan_path, reviewed, review)
        if decision["action"] != "refine_character":
            return decision
        plan = load_plan(plan_path)
        report = read_json(Path(reviewed) / "report.json")
        shot = decision["shot"]
        # Keep the original composition and immutable master identity.
        # Rejected derived images supply diagnosis, not a new identity.
        if report.get("anchor_sha256") is not None:
            if (report["anchor_sha256"] != anchor_sha
                    or report.get("direction_sha256") != plan["direction_sha256"]):
                raise ValueError("Review concerns another character or direction")
            composition = report["composition_sha256"]
        else:
            if Path(reviewed).resolve() != Path(originals).resolve():
                raise ValueError("Unrefined review must concern the original set")
            composition = decision["rejected_sha256"]
        selected(plan_path, originals, shot, composition)
        selected(plan_path, originals, plan["anchor_shot"], anchor_sha)
        result = generate(plan_path, originals, anchor_sha, shot, composition,
                          model, comfy, output, repair=decision)
        return {"decision": decision, "report": result}
    except Exception:
        logger.exception("Private character repair stopped")
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("plan", "originals", "reviewed", "review", "anchor_sha",
                 "model", "comfy_workspace", "output"):
        parser.add_argument(name)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    print(json.dumps(repair(args.plan, args.originals, args.reviewed, args.review,
                            args.anchor_sha, args.model, args.comfy_workspace,
                            args.output), indent=2))
