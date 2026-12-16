"""Plan the existing three-page garden pilot without starting inference."""
import argparse
from hashlib import sha256
import json
import logging
from pathlib import Path

from scripts.compare_print_reference import inspect
from scripts.print_story_contract import load_job
from scripts.verify_print_candidates import verify
from scripts.trial_print_reference import VERSION, write

logger = logging.getLogger(__name__)
ASSETS = ("plant-line", "water-line", "bloom-line")
IDENTITY = ("Preserve the exact robot from the supplied image: front-facing rounded "
            "head, two antennas, smiling face, chest panel, two legs, original "
            "watering-can right arm on the left side of the picture and round left "
            "hand on the right. Do not mirror or redesign the robot. ")
STYLE = (" Simple children's coloring page for ages 6 to 9. Bold black closed "
         "contours, white interiors, large open coloring areas, no gray shading, "
         "no large solid black areas, no text or border.")


def plan_from(job, job_hash, evidence, trial, result):
    """Bind exact inputs; the reused watering page is not approved."""
    try:
        assets = job["assets"]
        if (job["project"] != "garden-robots-pilot"
                or tuple(a["id"] for a in assets) != ASSETS
                or any(a["characters"] != ["bot"] for a in assets)
                or evidence["job_sha256"] != job_hash
                or trial["job_sha256"] != job_hash
                or trial["source_report_sha256"] != evidence["report_sha256"]
                or trial["asset"] != "water-line"
                or trial["anchor_status"] != "synthetic_test_fixture"
                or trial["mflux"] != VERSION
                or trial.get("reference_mode") not in ("anchor_only", "scene_layout")
                or result["owner_approved"] is not False):
            raise ValueError("Require exact garden pilot and compatible watering trial")
        scenes = []
        for index, asset in enumerate(assets):
            key = asset["id"]
            original = next(row for row in evidence["candidates"]
                            if row["file"] == key+"-1.png")
            if key == "water-line" and original["sha256"] != trial["composition_sha256"]:
                raise ValueError("Watering trial source differs from original job")
            scenes.append({"asset": key, "page": index+1,
                           "method": "reuse_trial" if key == "water-line" else "anchor_only",
                           "prompt": IDENTITY + asset["prompt"] + STYLE,
                           "source_sha256": original["sha256"],
                           "seed": 822801, "steps": 28})
        return {"schema": "penny.garden-continuity-plan/v1", "job_sha256": job_hash,
                "source_report_sha256": evidence["report_sha256"],
                "anchor_sha256": trial["anchor_sha256"], "model": trial["model"],
                "revision": trial["revision"], "mflux": VERSION,
                "water_trial_sha256": result["trial_sha256"],
                "water_candidate_sha256": result["candidate_sha256"],
                "scenes": scenes, "owner_approved": False, "publication_authorized": False}
    except Exception:
        logger.exception("Continuity plan refused")
        raise


def build(jobs, artwork, water):
    job, job_hash = load_job(jobs, "coloring_book")
    evidence = verify(jobs, "coloring_book", artwork)
    trial, result = inspect(water)
    return plan_from(job, job_hash, evidence, trial, result)


def fingerprint(plan):
    return sha256(json.dumps(plan, sort_keys=True, separators=(",", ":"),
                            allow_nan=False).encode()).hexdigest()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("jobs", "artwork", "water"):
        parser.add_argument(name)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    try:
        plan = build(args.jobs, args.artwork, args.water)
        if args.output:
            write(args.output, plan)
        print(json.dumps({"plan": plan, "plan_sha256": fingerprint(plan)}, indent=2))
    except Exception:
        logger.exception("Continuity planning failed")
        raise
