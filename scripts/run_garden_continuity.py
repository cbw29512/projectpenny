"""Resume a bounded continuity pilot; no scheduler, approval or automatic release."""
import argparse
import json
import logging
import os
from pathlib import Path

from penny.qc.macbook_admission import MacBookSlotBusy
from penny.qc.private_record import open_private_root
from scripts.compare_print_reference import inspect
from scripts.mlx_resident_monitor import AdmissionDeferred
from scripts.plan_garden_continuity import build, fingerprint
from scripts.print_story_contract import read_record
from scripts.render_garden_scene import completed, render
from scripts.trial_print_reference import write

logger = logging.getLogger(__name__)


def execute(plan, water, artwork, model_path, output, *, renderer=render):
    try:
        root = Path(output).absolute()
        root.mkdir(mode=0o700, exist_ok=True)
        os.close(open_private_root(root))
        plan_path = root/"plan.json"
        if not plan_path.exists():
            write(plan_path, plan)
        if plan_path.is_symlink() or read_record(plan_path)[0] != plan:
            raise ValueError("Existing continuity plan differs; use a fresh workspace")
        _, water_result = inspect(water)
        if (water_result["candidate_sha256"] != plan["water_candidate_sha256"]
                or water_result["trial_sha256"] != plan["water_trial_sha256"]):
            raise ValueError("Selected watering trial changed")
        rows = []
        for scene in plan["scenes"]:
            key = scene["asset"]
            if scene["method"] == "reuse_trial":
                result = water_result
            else:
                destination = root/key
                if destination.is_symlink():
                    raise ValueError("Unsafe scene path")
                if destination.exists():
                    if not (destination/"result.json").is_file():
                        raise ValueError(f"Partial scene retained: {key}; review before retry")
                    result = completed(destination, plan, scene)
                    logger.info("Reused verified completed scene %s", key)
                else:
                    try:
                        renderer(plan, scene, water, artwork, model_path, destination)
                    except (MacBookSlotBusy, AdmissionDeferred):
                        return {"schema": "penny.garden-continuity-status/v1",
                                "state": "deferred", "next_asset": key, "completed": rows,
                                "plan_sha256": fingerprint(plan), "owner_approved": False}
                    result = completed(destination, plan, scene)
            source = Path(water).absolute() if scene["method"] == "reuse_trial" else destination
            rows.append({"asset": key, "page": scene["page"], "method": scene["method"],
                         "candidate_path": str(source/"candidate.png"),
                         "candidate_sha256": result["candidate_sha256"],
                         "trial_sha256": result["trial_sha256"],
                         "elapsed_seconds": result["elapsed_seconds"],
                         "mid_gray_percent": result["mid_gray_percent"]})
        if len({row["candidate_sha256"] for row in rows}) != len(rows):
            raise ValueError("Different scenes must not reuse identical image bytes")
        report = {"schema": "penny.garden-continuity-result/v1", "state": "awaiting_owner",
                  "plan_sha256": fingerprint(plan), "scenes": rows, "owner_approved": False,
                  "publication_authorized": False, "visual_continuity_verified": False}
        target = root/"result.json"
        if not target.exists():
            write(target, report)
        if target.is_symlink() or read_record(target)[0] != report:
            raise ValueError("Existing continuity result differs")
        return report
    except Exception:
        logger.exception("Continuity batch stopped; preserve completed scenes")
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("jobs", "artwork", "water", "model_path", "output"):
        parser.add_argument(name)
    parser.add_argument("--execute", action="store_true",
                        help="Explicit owner request to render; default is read-only plan")
    args = parser.parse_args()
    try:
        os.umask(0o077)
        plan = build(args.jobs, args.artwork, args.water)
        row = execute(plan, args.water, args.artwork, args.model_path, args.output) if args.execute else plan
        print(json.dumps(row, indent=2))
        return 75 if row.get("state") == "deferred" else 0
    except Exception:
        logger.exception("Continuity pilot failed")
        return 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
