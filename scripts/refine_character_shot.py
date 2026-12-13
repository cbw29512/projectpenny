"""Owner-side character continuity trial from two exact artwork selections."""
import argparse
from hashlib import sha256
from io import BytesIO
import json
import logging
from pathlib import Path
from uuid import uuid4

if __package__:
    from .cinematic_shot_graph import load_plan, WIDTH, HEIGHT
    from .cinematic_motion_graph import preflight
    from .character_reference_graph import workflow, MODELS, targets
    from .selected_shot_artwork import selected
    from .local_comfy_client import request, render
else:
    from cinematic_shot_graph import load_plan, WIDTH, HEIGHT
    from cinematic_motion_graph import preflight
    from character_reference_graph import workflow, MODELS, targets
    from selected_shot_artwork import selected
    from local_comfy_client import request, render

logger = logging.getLogger(__name__)


def generate(plan_path, artwork, anchor_sha, shot_id, target_sha, model, comfy, output, *, repair=None):
    try:
        from PIL import Image
        plan = load_plan(plan_path)
        if shot_id not in targets(plan) or model not in MODELS:
            raise ValueError("Unsupported character trial")
        shot = next(row for row in plan["shots"] if row["id"] == shot_id)
        attempt = 0
        if repair is not None:
            if (repair["action"] != "refine_character" or repair["shot"] != shot_id
                    or repair["direction_sha256"] != plan["direction_sha256"]
                    or type(repair["next_attempt"]) is not int
                    or not 1 <= repair["next_attempt"] <= 4
                    or not isinstance(repair["correction"], str)
                    or not 1 <= len(repair["correction"].strip()) <= 2000):
                raise ValueError("Invalid scoped repair decision")
            attempt = repair["next_attempt"]
            # Keep the hashed project plan unchanged; feedback only augments this render.
            shot = {**shot, "correction": shot["correction"] +
                    ". Correct these visual defects only: " + repair["correction"]}
        anchor = selected(plan_path, artwork, plan["anchor_shot"], anchor_sha)
        target = selected(plan_path, artwork, shot_id, target_sha)
        if anchor_sha == target_sha:
            raise ValueError("Anchor and composition must be distinct")
        comfy = Path(comfy).resolve(strict=True)
        inputs = (comfy / "input").resolve(strict=True)
        if not inputs.is_relative_to(comfy):
            raise ValueError("ComfyUI input directory escapes workspace")
        root = Path(output).resolve()
        root.mkdir(mode=0o700, exist_ok=False)
        run = uuid4().hex
        names = [f"penny-character-{run}-{kind}.png" for kind in ("anchor", "target")]
        for name, data in zip(names, (anchor, target)):
            with (inputs / name).open("xb") as out:
                out.write(data)
        report = {"schema": "penny.opening-artwork/v1", "checkpoint": model,
                  "plan_sha256": sha256(Path(plan_path).read_bytes()).hexdigest(),
                  "width": WIDTH, "height": HEIGHT, "candidates": [],
                  "anchor_sha256": anchor_sha, "composition_sha256": target_sha,
                  "direction_sha256": plan["direction_sha256"],
                  "repair_attempt": attempt,
                  "repair_review_sha256": repair["review_sha256"] if repair else None,
                  "creative_approved": False, "native_accepted": False,
                  "publication_authorized": False}
        for variant in (1, 2):
            key = f"{shot_id}-{variant}"
            seed = 822700 + attempt * 100 + variant
            graph = workflow(plan, shot, names[1], names[0], model, seed,
                             f"penny/character/{run}/{key}")
            (root / (key + ".workflow.json")).write_text(json.dumps(graph, indent=2))
            preflight(graph, request)
            prompt_id, raw = render(graph)
            with Image.open(BytesIO(raw)) as img:
                if img.format != "PNG" or img.size != (WIDTH, HEIGHT):
                    raise ValueError("Unexpected reference candidate format")
                img.load()
            (root / (key + ".png")).write_bytes(raw)
            report["candidates"].append({"shot": shot_id, "file": key + ".png",
                                         "seed": seed, "prompt_id": prompt_id,
                                         "sha256": sha256(raw).hexdigest()})
            temp = root / "report.tmp"
            temp.write_text(json.dumps(report, indent=2))
            temp.replace(root / "report.json")
        return report
    except Exception:
        logger.exception("Reference trial stopped; preserve completed candidates")
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("plan", "artwork", "anchor_sha", "shot_id", "target_sha",
                 "model", "comfy_workspace", "output"):
        parser.add_argument(name)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    print(json.dumps(generate(args.plan, args.artwork, args.anchor_sha, args.shot_id,
                              args.target_sha, args.model, args.comfy_workspace,
                              args.output), indent=2))
