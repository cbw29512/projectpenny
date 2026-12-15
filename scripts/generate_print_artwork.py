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


def installed_checkpoints(transport=request):
    """Read the existing loader inventory without submitting a render."""
    try:
        info = transport("/object_info/CheckpointLoaderSimple")
        models = info["CheckpointLoaderSimple"]["input"]["required"]["ckpt_name"][0]
        if type(models) is not list or any(type(name) is not str or not name for name in models):
            raise ValueError("Invalid ComfyUI checkpoint inventory")
        return models
    except Exception:
        logger.exception("Checkpoint inventory unavailable")
        raise


def require_checkpoint(checkpoint, transport=request):
    try:
        if type(checkpoint) is not str or not checkpoint or checkpoint not in installed_checkpoints(transport):
            raise ValueError("Requested SDXL checkpoint not installed")
        return checkpoint
    except Exception:
        logger.exception("Print checkpoint preflight refused")
        raise


def checkpoint_report(root, report):
    # Each completed image has a durable receipt. Never overwrite a prior run.
    temp = root / "report.tmp"
    with temp.open("x", encoding="utf-8") as target:
        json.dump(report, target, indent=2)
    temp.replace(root / "report.json")


def render_candidate(job, asset, panel, checkpoint, index, variant, root, run, *, correction=None):
    """One deterministic original or alternate; reuse the existing SDXL graph."""
    try:
        from PIL import Image
        name = asset["id"] + f"-{variant}"
        seed = 722001 + 2 * index + variant
        graph, dimensions = print_graph(job, asset, panel, checkpoint, seed,
                                        f"penny/print/{run}/{name}")
        if correction is not None:
            graph["2"]["inputs"]["text"] = correction["positive"] + " " + graph["2"]["inputs"]["text"]
        with (root / (name + ".workflow.json")).open("x", encoding="utf-8") as out:
            json.dump(graph, out, indent=2)
        prompt_id, raw = render(graph)
        with Image.open(BytesIO(raw)) as image:
            if image.format != "PNG" or image.size != dimensions or image.mode not in ("RGB", "L"):
                raise ValueError("Unexpected print candidate format")
            image.load()
        with (root / (name + ".png")).open("xb") as out:
            out.write(raw)
        return {"asset": asset["id"], "file": name + ".png",
                "sha256": sha256(raw).hexdigest(), "width": dimensions[0],
                "height": dimensions[1], "seed": seed, "prompt_id": prompt_id}
    except Exception:
        logger.exception("Single print candidate stopped; preserve workflow evidence")
        raise


def generate(jobs, kind, checkpoint, output, *, variants=2):
    try:
        if type(variants) is not int or variants not in (1, 2):
            raise ValueError("Require one or two explicit candidates per asset")
        job, digest = load_job(jobs, kind)
        require_checkpoint(checkpoint, request)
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
                row = render_candidate(job, asset, panels[asset["id"]],
                                       checkpoint, index, variant, root, run)
                report["candidates"].append(row)
                checkpoint_report(root, report)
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
