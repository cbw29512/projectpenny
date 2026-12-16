"""Run one anchor-only FLUX experiment from exact retained trial evidence."""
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
from scripts.compare_print_reference import inspect, digest
from scripts.mlx_reference_models import pinned_snapshot
from scripts.mlx_resident_monitor import supervised, AdmissionDeferred
from scripts.print_reference_fixture import SIZE, preview
from scripts.print_scene_layout import build_layout
from scripts.run_print_draft import require_idle
from scripts.trial_print_reference import VERSION, command_for, observe_idle, write

logger = logging.getLogger(__name__)
PROMPT = ("Draw the exact same friendly robot shown in the reference, standing beside "
          "one small sprout. Water flows from its built-in right-hand watering can "
          "onto the sprout. Keep the twin antennas, rounded head, smiling face, "
          "rectangular chest panel, two arms and two legs. The watering can replaces "
          "its right hand. Simple garden coloring page for children ages 6 to 9, "
          "bold black outlines, large empty white areas, minimal flowers and fence. "
          "White background, no gray shading or hatching.")


SPATIAL_PROMPT = ("Keep the exact front-facing robot from the reference. Do not mirror it. "
    "On the LEFT side of the picture, keep the original watering-can attachment "
    "on the robot's right arm, with its spout pointing down toward a small sprout "
    "directly below it. Draw three outlined water droplets falling onto the sprout. "
    "On the RIGHT side of the picture, keep the original round empty left hand. "
    "Preserve both antennas, smiling face, chest panel, legs and feet. "
    "Draw a few large outlined flowers and a low picket fence behind the robot. "
    "Simple black contour coloring page for ages 6 to 9, white interiors, "
    "including the leaves and soil; no large solid black areas or gray shading.")


def inputs(baseline, model_name, revision, *, spatial=False, layout=False):
    """Retain exact earlier bytes; only the anchor enters the renderer."""
    trial, result = inspect(baseline)
    if (trial["asset"] != "water-line" or trial["anchor_status"] != "synthetic_test_fixture"
            or trial["steps"] != 28 or trial["seed"] != 822801
            or trial["model"] != model_name or trial["revision"] != revision
            or trial["mflux"] != VERSION
            or trial.get("reference_mode", "dual") != ("anchor_only" if spatial or layout else "dual")):
        raise ValueError("Require the original pinned watering baseline")
    if spatial or layout:
        command = trial["command"]
        if command[command.index("--prompt")+1] != (SPATIAL_PROMPT if layout else PROMPT):
            raise ValueError("Require original single-reference prompt baseline")
    return trial, result


def run(baseline, model_path, output, *, spatial=False, layout=False):
    try:
        if spatial and layout:
            raise ValueError("Choose one experimental mode")
        if platform.system() != "Darwin" or platform.machine() != "arm64" or version("mflux") != VERSION:
            raise ValueError("Require installed Apple Silicon MFlux 0.24.0")
        model, model_name, revision = pinned_snapshot(model_path, "q8")
        cli = Path(sys.executable).parent / "mflux-generate-flux2-edit"
        if not cli.is_file() or not os.access(cli, os.X_OK):
            raise ValueError("Missing installed MFlux edit executable")
        baseline = Path(baseline)
        prior, result = inputs(baseline, model_name, revision, spatial=spatial, layout=layout)
        root = Path(output).absolute()
        command = command_for(cli, model, root, SPATIAL_PROMPT if spatial or layout else PROMPT, steps=28, seed=822801, anchor_only=True)
        if layout:
            command[command.index("--image-paths")+1] = str(root/"layout.png")
        raw = {name: (baseline / name).read_bytes() for name in ("anchor.png", "composition.png")}
        for name, key in (("anchor.png", "anchor_sha256"), ("composition.png", "composition_sha256")):
            if sha256(raw[name]).hexdigest() != prior[key]:
                raise ValueError("Baseline input changed")
        # Keep the old scene on disk for the comparison sheet, not inference.
        trial = {**prior, "reference_mode": "anchor_only", "reference_count": 1,
                 "composition_used_for_inference": False, "command": command,
                 "baseline_candidate_sha256": result["candidate_sha256"],
                 "baseline_trial_sha256": result["trial_sha256"],
                 "experiment": ("scene_layout_only" if layout else "spatial_prompt_only" if spatial
                                else "remove_composition_and_simplify_prompt")}
        env = {**os.environ, "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1",
               "HF_HUB_DISABLE_TELEMETRY": "1"}
        def prepare():
            root.mkdir(mode=0o700, exist_ok=False)
            for name, data in raw.items():
                with (root/name).open("xb") as target:
                    target.write(data)
            if layout:
                build_layout(root/"anchor.png", root/"layout.png")
                trial.update(reference_mode="scene_layout", layout_sha256=digest(root/"layout.png"))
            write(root/"trial.json", trial)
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
        candidate_hash = digest(path)
        with Image.open(path) as image:
            if image.format != "PNG" or image.size != SIZE:
                raise ValueError("Unexpected anchor-only trial dimensions")
            image.load()
            histogram = image.convert("L").histogram()
        preview(root)
        report = {"schema": "penny.print-reference-result/v1", "asset": prior["asset"],
                  "candidate_sha256": candidate_hash, "trial_sha256": digest(root/"trial.json"),
                  "preview_sha256": digest(root/"preview.jpg"),
                  "mid_gray_percent": round(100*sum(histogram[40:216])/sum(histogram), 2),
                  "elapsed_seconds": round(monotonic()-started, 2),
                  "state": "awaiting_owner", "owner_approved": False,
                  "publication_authorized": False}
        write(root/"result.json", report)
        inspect(root)
        return report
    except (MacBookSlotBusy, AdmissionDeferred):
        logger.info("Anchor-only trial deferred before rendering")
        raise
    except Exception:
        logger.exception("Anchor-only trial stopped; preserve evidence")
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("baseline", "model_path", "output"):
        parser.add_argument(name)
    parser.add_argument("--spatial", action="store_true")
    parser.add_argument("--layout", action="store_true")
    os.umask(0o077)
    logging.basicConfig(level=logging.INFO)
    try:
        print(json.dumps(run(**vars(parser.parse_args())), indent=2))
    except (MacBookSlotBusy, AdmissionDeferred):
        print(json.dumps({"state": "deferred", "reason": "resource_busy"}))
        raise SystemExit(75)
