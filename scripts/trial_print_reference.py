"""One controlled local FLUX reference trial against a retained SDXL scene."""
import argparse
from hashlib import sha256
from importlib.metadata import version
import json
import logging
import os
from pathlib import Path
import platform
import sys
from time import monotonic

from penny.qc.macbook_admission import worker_slot, MacBookSlotBusy
from penny.qc.ollama_transport import local_request
from scripts.mlx_reference_models import pinned_snapshot
from scripts.mlx_resident_monitor import memory_sample, supervised, AdmissionDeferred
from scripts.print_reference_fixture import SIZE, draw_fixture, preview
from scripts.print_story_contract import load_job
from scripts.run_print_draft import require_idle
from scripts.verify_print_candidates import verify

logger = logging.getLogger(__name__)
VERSION = "0.24.0"
STEPS = (8, 12, 16, 20, 28, 50)


def prompt_for(job, asset):
    cast = {row["id"]: row for row in job["characters"]}
    identity = ". ".join(cast[key]["description"] + ". " + cast[key]["continuity"]
                         for key in asset["characters"])
    return ("Recreate image 1 as a new children's coloring page. Image 2 is the exact "
            "character design reference. Replace the inconsistent robot in image 1 with "
            "the same robot from image 2. Preserve its silhouette, twin antennas, dome "
            "head, chest panel and integral watering-can right hand. "
            + identity + ". Show this action clearly: " + asset["prompt"] +
            ". Use simple bold black closed outlines, large empty white coloring areas, "
            "a sparse garden background, pure white interiors and no shading, "
            "hatching, solid black backgrounds, text or page borders.")


def command_for(cli, model, root, prompt, *, steps, seed, anchor_only=False):
    if steps not in STEPS or type(seed) is not int or not 0 <= seed < 2**32:
        raise ValueError("Invalid controlled trial settings")
    references = [str(root/"anchor.png")] if anchor_only else [str(root/"composition.png"), str(root/"anchor.png")]
    return [str(cli), "--model", str(model), "--base-model", "flux2-klein-base-4b",
            "--image-paths", *references,
            "--prompt", prompt, "--width", str(SIZE[0]), "--height", str(SIZE[1]),
            "--steps", str(steps), "--guidance", "1.5", "--seed", str(seed),
            "--low-ram", "--metadata", "--output", str(root/"candidate.png")]


def observe_idle():
    if local_request("/api/ps", timeout=5, max_response_bytes=1024**2)["models"]:
        raise RuntimeError("Unexpected resident Ollama model during FLUX trial")
    return memory_sample()


def write(path, row):
    with path.open("x", encoding="utf-8") as target:
        json.dump(row, target, indent=2, allow_nan=False)


def run(jobs, artwork, model_path, output, *, asset_id, steps=28, seed=822801):
    try:
        if platform.system() != "Darwin" or platform.machine() != "arm64" or version("mflux") != VERSION:
            raise ValueError("Require existing Apple Silicon MFlux 0.24.0 environment")
        model, model_name, revision = pinned_snapshot(model_path, "q8")
        cli = Path(sys.executable).parent / "mflux-generate-flux2-edit"
        if not cli.is_file() or not os.access(cli, os.X_OK):
            raise ValueError("Existing MFlux edit executable missing")
        job, job_hash = load_job(jobs, "coloring_book")
        evidence = verify(jobs, "coloring_book", artwork)
        asset = next(row for row in job["assets"] if row["id"] == asset_id)
        if asset["characters"] != ["bot"] or job["project"] != "garden-robots-pilot":
            raise ValueError("Synthetic robot fixture is scoped to the garden pilot")
        source = next(row for row in evidence["candidates"] if row["file"] == asset_id+"-1.png")
        raw = (Path(artwork) / source["file"]).read_bytes()
        if sha256(raw).hexdigest() != source["sha256"]:
            raise ValueError("Composition source changed")
        root = Path(output).absolute()
        prompt = prompt_for(job, asset)
        command = command_for(cli, model, root, prompt, steps=steps, seed=seed)
        env = {**os.environ, "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1",
               "HF_HUB_DISABLE_TELEMETRY": "1"}
        def prepare():
            root.mkdir(mode=0o700, exist_ok=False)
            (root/"composition.png").write_bytes(raw)
            draw_fixture(root/"anchor.png")
            write(root/"trial.json", {"schema": "penny.print-reference-trial/v1",
                  "job_sha256": job_hash, "source_report_sha256": evidence["report_sha256"],
                  "composition_sha256": source["sha256"],
                  "anchor_sha256": sha256((root/"anchor.png").read_bytes()).hexdigest(),
                  "anchor_status": "synthetic_test_fixture", "asset": asset_id,
                  "model": model_name, "revision": revision, "mflux": VERSION,
                  "command": command, "steps": steps, "seed": seed, "owner_approved": False})
        def record(row):
            with (root/"memory.jsonl").open("a", encoding="utf-8") as target:
                target.write(json.dumps(row)+"\n")
        started = monotonic()
        with worker_slot("penny"):
            require_idle()
            supervised(command, env=env, log=root/"renderer.log", record=record,
                       observe=observe_idle, prepare=prepare, settle_after_exit=True)
        from PIL import Image
        path = root/"candidate.png"
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 8*1024**2:
            raise ValueError("Missing or oversized FLUX output")
        with Image.open(path) as image:
            if image.format != "PNG" or image.size != SIZE:
                raise ValueError("Unexpected reference trial dimensions")
            image.load()
            hist = image.convert("L").histogram()
        result = {"schema": "penny.print-reference-result/v1",
                  "asset": asset_id, "candidate_sha256": sha256(path.read_bytes()).hexdigest(),
                  "trial_sha256": sha256((root/"trial.json").read_bytes()).hexdigest(),
                  "mid_gray_percent": round(100*sum(hist[40:216])/sum(hist), 2),
                  "elapsed_seconds": round(monotonic()-started, 2),
                  "state": "awaiting_owner", "owner_approved": False,
                  "publication_authorized": False}
        preview(root)
        result["preview_sha256"] = sha256((root/"preview.jpg").read_bytes()).hexdigest()
        write(root/"result.json", result)
        return result
    except (MacBookSlotBusy, AdmissionDeferred):
        logger.info("Reference trial deferred before rendering")
        raise
    except Exception:
        logger.exception("Print reference trial stopped; preserve evidence")
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("jobs", "artwork", "model_path", "output"):
        parser.add_argument(name)
    parser.add_argument("--asset-id", required=True)
    parser.add_argument("--steps", type=int, choices=STEPS, default=28)
    parser.add_argument("--seed", type=int, default=822801)
    os.umask(0o077)
    logging.basicConfig(level=logging.INFO)
    try:
        print(json.dumps(run(**vars(parser.parse_args())), indent=2))
    except (MacBookSlotBusy, AdmissionDeferred):
        print(json.dumps({"state": "deferred", "reason": "resource_busy",
                          "owner_approved": False}))
        raise SystemExit(75)
