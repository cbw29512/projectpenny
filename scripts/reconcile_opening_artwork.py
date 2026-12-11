"""Reconcile explicitly selected original and reference-refined opening artwork."""
import argparse
from hashlib import sha256
import json
import logging
from pathlib import Path

if __package__:
    from .cinematic_shot_graph import load_plan, WIDTH, HEIGHT
    from .video_project_direction import targets
    from .selected_shot_artwork import selected
    from .opening_edit_contract import read_json
else:
    from cinematic_shot_graph import load_plan, WIDTH, HEIGHT
    from video_project_direction import targets
    from selected_shot_artwork import selected
    from opening_edit_contract import read_json

logger = logging.getLogger(__name__)


def reconcile(plan_path, originals, choices, output):
    """Freeze one candidate per shot, retaining source reports and identity lineage."""
    try:
        plan = load_plan(plan_path)
        plan_hash = sha256(Path(plan_path).read_bytes()).hexdigest()
        decision = read_json(choices)
        shots = [row["id"] for row in plan["shots"]]
        rows = decision["shots"]
        if (decision["schema"] != "penny.artwork-selection/v1"
                or decision["plan_sha256"] != plan_hash
                or [row["shot"] for row in rows] != shots):
            raise ValueError("Exactly one explicit choice per planned shot required")
        originals = Path(originals).resolve(strict=True)
        source_report = read_json(originals / "report.json")
        if "anchor_sha256" in source_report:
            raise ValueError("Original artwork must be the unrefined source")
        anchor = next(row["sha256"] for row in rows if row["shot"] == plan["anchor_shot"])
        staged = []
        # Verify all choices before creating any final assets.
        for row in rows:
            shot, digest = row["shot"], row["sha256"]
            source = Path(row["directory"]).resolve(strict=True)
            report = read_json(source / "report.json")
            if shot in targets(plan):
                if (source == originals or report.get("anchor_sha256") != anchor
                        or report.get("direction_sha256") != plan["direction_sha256"]
                        or not report.get("composition_sha256")):
                    raise ValueError("Refined shot must use the selected master character")
                selected(plan_path, originals, shot, report["composition_sha256"])
            elif source != originals:
                raise ValueError("Unrefined shot must come from original set")
            if report.get("width") != WIDTH or report.get("height") != HEIGHT:
                raise ValueError("Inconsistent artwork dimensions")
            raw = selected(plan_path, source, shot, digest)
            candidate = next(c for c in report["candidates"]
                             if c["shot"] == shot and c["sha256"] == digest)
            staged.append((shot, raw, candidate, report))
        root = Path(output).resolve()
        root.mkdir(mode=0o700, exist_ok=False)
        final = {"schema": "penny.opening-artwork/v1", "plan_sha256": plan_hash,
                 "checkpoint": "mixed-reviewed-candidates", "width": WIDTH,
                 "height": HEIGHT, "anchor_sha256": anchor, "candidates": [],
                 "direction_sha256": plan["direction_sha256"],
                 "creative_approved": False, "native_accepted": False,
                 "publication_authorized": False}
        for shot, raw, candidate, report in staged:
            # Compatible filename contract for the existing animation engine.
            name = shot + "-1.png"
            with (root / name).open("xb") as out:
                out.write(raw)
            source_name = shot + ".source.json"
            (root / source_name).write_text(json.dumps(report, indent=2))
            final["candidates"].append({**candidate, "file": name,
                                        "source_file": candidate["file"],
                                        "source_report": source_name,
                                        "source_checkpoint": report["checkpoint"]})
        (root / "selection.json").write_text(json.dumps(decision, indent=2))
        (root / "report.json").write_text(json.dumps(final, indent=2))
        return final
    except Exception:
        logger.exception("Artwork reconciliation refused; preserve original assets")
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("plan", "originals", "choices", "output"):
        parser.add_argument(name)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    print(json.dumps(reconcile(args.plan, args.originals, args.choices, args.output), indent=2))
