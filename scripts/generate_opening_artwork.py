"""Generate two reproducible SDXL alternatives per opening shot."""
import argparse
from hashlib import sha256
from io import BytesIO
import json
import logging
from pathlib import Path
import time
from uuid import uuid4

if __package__:
    from .cinematic_shot_graph import load_plan, workflow, WIDTH, HEIGHT
    from .local_comfy_client import request, render
else:
    from cinematic_shot_graph import load_plan, workflow, WIDTH, HEIGHT
    from local_comfy_client import request, render

logger = logging.getLogger(__name__)


def generate(plan_path, checkpoint, output):
    try:
        from PIL import Image
        plan = load_plan(plan_path)
        root = Path(output).resolve()
        root.mkdir(mode=0o700, exist_ok=False)
        model_info = request("/object_info/CheckpointLoaderSimple")
        choices = model_info["CheckpointLoaderSimple"]["input"]["required"]["ckpt_name"][0]
        if checkpoint not in choices:
            raise ValueError("Requested checkpoint is not installed")
        report = {"schema": "penny.opening-artwork/v1", "checkpoint": checkpoint,
                  "plan_sha256": sha256(Path(plan_path).read_bytes()).hexdigest(),
                  "width": WIDTH, "height": HEIGHT, "candidates": [],
                  "creative_approved": False, "native_accepted": False,
                  "publication_authorized": False}
        run = uuid4().hex
        for index, shot in enumerate(plan["shots"]):
            for variant in range(2):
                key = f"{shot['id']}-{variant+1}"
                seed = 217301 + index * 2 + variant
                graph = workflow(plan, shot, checkpoint, seed, f"penny/{run}/{key}")
                (root / (key + ".workflow.json")).write_text(json.dumps(graph, indent=2))
                logger.info("Rendering %s", key)
                start = time.monotonic()
                prompt_id, raw = render(graph)
                with Image.open(BytesIO(raw)) as img:
                    if img.format != "PNG" or img.size != (WIDTH, HEIGHT):
                        raise ValueError("Unexpected generated image format")
                    img.load()
                (root / (key + ".png")).write_bytes(raw)
                report["candidates"].append({
                    "shot": shot["id"], "file": key + ".png", "seed": seed,
                    "prompt_id": prompt_id, "sha256": sha256(raw).hexdigest(),
                    "seconds": round(time.monotonic() - start, 2)})
                # Persist completed candidates after every shot, not only at end.
                temp = root / "report.tmp"
                temp.write_text(json.dumps(report, indent=2))
                temp.replace(root / "report.json")
        return report
    except Exception:
        logger.exception("Opening artwork generation stopped; preserve completed assets")
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("plan", "checkpoint", "output"):
        parser.add_argument(name)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    print(json.dumps(generate(args.plan, args.checkpoint, args.output), indent=2))
