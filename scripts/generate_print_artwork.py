"""Generate bounded, reproducible print artwork candidates using local ComfyUI."""
import argparse
from hashlib import sha256
from io import BytesIO
import json
import logging
from pathlib import Path
from uuid import uuid4

from scripts.print_story_contract import load_job
from scripts.print_story_graph import print_graph
from scripts.local_comfy_client import request, render

logger = logging.getLogger(__name__)


def generate(jobs, kind, checkpoint, output, *, variants=2):
    try:
        if type(variants) is not int or variants not in (1, 2):
            raise ValueError("Require one or two explicit candidates per asset")
        from PIL import Image
        job, digest = load_job(jobs, kind)
        info = request("/object_info/CheckpointLoaderSimple")
        models = info["CheckpointLoaderSimple"]["input"]["required"]["ckpt_name"][0]
        if checkpoint not in models:
            raise ValueError("Requested SDXL checkpoint not installed")
        panels = {p["asset"]: p for page in job["layout"]["pages"] for p in page["panels"]}
        root = Path(output)
        root.mkdir(mode=0o700, exist_ok=False)
        report = {"schema": "penny.story-print-artwork/v1", "job_sha256": digest,
                  "checkpoint": checkpoint, "variants_per_asset": variants, "candidates": [],
                  "creative_approved": False, "native_accepted": False,
                  "publication_authorized": False}
        run = uuid4().hex
        for index, asset in enumerate(job["assets"]):
            for variant in range(1, variants + 1):
                name = asset["id"] + f"-{variant}"
                seed = 722001 + 2 * index + variant
                graph, dimensions = print_graph(job, asset, panels[asset["id"]],
                                                checkpoint, seed, f"penny/print/{run}/{name}")
                (root / (name + ".workflow.json")).write_text(json.dumps(graph, indent=2))
                prompt_id, raw = render(graph)
                with Image.open(BytesIO(raw)) as image:
                    if image.format != "PNG" or image.size != dimensions:
                        raise ValueError("Unexpected print candidate format")
                    image.load()
                (root / (name + ".png")).write_bytes(raw)
                report["candidates"].append({"asset": asset["id"], "file": name + ".png",
                    "sha256": sha256(raw).hexdigest(), "width": dimensions[0],
                    "height": dimensions[1], "seed": seed, "prompt_id": prompt_id})
                temp = root / "report.tmp"
                temp.write_text(json.dumps(report, indent=2))
                temp.replace(root / "report.json")
        return report
    except Exception:
        logger.exception("Print generation stopped; preserve completed candidates")
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("jobs", "kind", "checkpoint", "output"):
        parser.add_argument(name)
    parser.add_argument("--variants", type=int, choices=(1, 2), default=2)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    print(json.dumps(generate(args.jobs, args.kind, args.checkpoint, args.output, variants=args.variants), indent=2))
