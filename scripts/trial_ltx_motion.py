"""Bounded local LTX image-to-video qualification using existing FLUX evidence."""
import argparse
from fractions import Fraction
from hashlib import sha256
from importlib.metadata import version
import json
import logging
import os
from pathlib import Path
import platform
import subprocess
import sys
from time import monotonic

from penny.qc.macbook_admission import worker_slot, MacBookSlotBusy
from scripts.compare_print_reference import inspect, digest
from scripts.inspect_animated_video import digest as video_digest
from scripts.mlx_resident_monitor import supervised, AdmissionDeferred
from scripts.run_print_draft import require_idle
from scripts.reuse_ltx_motion import reusable
from scripts.trial_print_reference import observe_idle, write

logger = logging.getLogger(__name__)
MODEL = "dgrauet/ltx-2.3-mlx-q8"
PACKAGE = "0.18.0"
WIDTH, HEIGHT, FRAMES, FPS = 448, 576, 97, 24
PROMPT = ("The same friendly black-and-white line-art garden robot gently nods "
          "and blinks. Its watering-can arm tilts slightly and three outlined "
          "droplets fall toward the small plant. Keep the original robot, "
          "antennae, arm positions and garden design consistent. Stationary "
          "camera, smooth gentle subject motion, crisp simple outlines.")


PROMPTS = {
    "water-line": PROMPT,
    "plant-line": ("The same friendly black-and-white garden robot gently lowers its round hand "
                   "toward the planting bed, then looks at the seed. Preserve its twin antennae, "
                   "watering-can attachment, outlines and garden composition. Stationary camera."),
    "bloom-line": ("The same friendly black-and-white garden robot smiles and nods at the "
                   "blooming flowers as their petals sway gently. Preserve the robot's original "
                   "design, watering-can arm and outlines. Stationary camera."),
}


def command_for(cli, root, *, asset="water-line"):
    return [str(cli), "generate", "--model", MODEL, "--prompt", PROMPTS[asset],
            "--image", str(root/"source.png"), "--distilled", "--low-ram",
            "--no-audio", "--width", str(WIDTH), "--height", str(HEIGHT),
            "--frames", str(FRAMES), "--frame-rate", str(FPS), "--seed", "42001",
            "--output", str(root/"candidate.mp4")]


def cached_model(cache):
    root = Path(cache).resolve(strict=True)/"models--dgrauet--ltx-2.3-mlx-q8"
    revision = (root/"refs/main").read_text().strip()
    if len(revision) != 40 or any(c not in "0123456789abcdef" for c in revision):
        raise ValueError("Invalid local LTX revision")
    snapshot = root/"snapshots"/revision
    if not snapshot.is_dir() or not any(snapshot.glob("*.safetensors")):
        raise ValueError("Local LTX Q8 snapshot unavailable; no download attempted")
    return revision


def validate_probe(probe):
    streams = probe["streams"]
    if len(streams) != 1:
        raise ValueError("Expected one silent video stream")
    v = streams[0]
    if ((v["codec_type"], v["width"], v["height"], int(v["nb_read_frames"]))
            != ("video", WIDTH, HEIGHT, FRAMES)
            or Fraction(v["avg_frame_rate"]) != FPS):
        raise ValueError("Unexpected LTX clip geometry or frame count")


def run(source, cache, output):
    try:
        if (platform.system(), platform.machine(), version("ltx-pipelines-mlx")) != (
                "Darwin", "arm64", PACKAGE):
            raise ValueError("Require existing LTX MLX 0.18.0 Apple Silicon environment")
        cli = Path(sys.executable).parent/"ltx-2-mlx"
        if not cli.is_file() or not os.access(cli, os.X_OK):
            raise ValueError("Existing LTX CLI unavailable")
        help_text = subprocess.check_output([str(cli), "generate", "--help"], text=True, timeout=30)
        root = Path(output).absolute()
        trial, prior = inspect(source)
        command = command_for(cli, root, asset=trial['asset'])
        if any(flag not in help_text for flag in command if flag.startswith("--")):
            raise ValueError("Installed CLI does not support trial flags")
        cache = Path(cache).resolve(strict=True)
        revision = cached_model(cache)
        raw = (Path(source)/"candidate.png").read_bytes()
        if sha256(raw).hexdigest() != prior["candidate_sha256"]:
            raise ValueError("FLUX source changed")
        env = {**os.environ, "HF_HUB_CACHE": str(cache), "HF_HUB_OFFLINE": "1",
               "TRANSFORMERS_OFFLINE": "1", "HF_HUB_DISABLE_TELEMETRY": "1"}
        identity = {"schema": "penny.ltx-motion-trial/v1",
                    "source_sha256": prior["candidate_sha256"], "source_trial_sha256": prior["trial_sha256"],
                    "model": MODEL, "revision": revision, "package": PACKAGE,
                    "command": command, "owner_approved": False, "publication_authorized": False}
        def prepare():
            root.mkdir(mode=0o700, exist_ok=False)
            (root/"source.png").write_bytes(raw)
            write(root/"trial.json", identity)
        def record(row):
            with (root/"memory.jsonl").open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(row)+"\n")
        started = monotonic()
        with worker_slot("penny"):
            prior_render = reusable(root.parent, identity)
            if prior_render is not None:
                directory, result = prior_render
                logger.info("Reusing exact completed motion: %s", directory)
                return {**result, "reused": True, "directory": str(directory)}
            require_idle()
            supervised(command, env=env, log=root/"renderer.log", record=record,
                       observe=observe_idle, prepare=prepare, settle_after_exit=True)
            path = root/"candidate.mp4"
            before = video_digest(path)
            probe = json.loads(subprocess.check_output(["/opt/homebrew/bin/ffprobe",
                "-v", "error", "-count_frames", "-show_streams", "-of", "json", str(path)], timeout=120))
            validate_probe(probe)
            subprocess.run(["/opt/homebrew/bin/ffmpeg", "-nostdin", "-v", "error",
                "-xerror", "-i", str(path), "-f", "null", "-"], check=True, timeout=120)
            if video_digest(path) != before or digest(root/"source.png") != prior["candidate_sha256"]:
                raise ValueError("Trial evidence changed")
            result = {"schema": "penny.ltx-motion-result/v1", "video_sha256": before,
                      "trial_sha256": digest(root/"trial.json"), "width": WIDTH, "height": HEIGHT,
                      "frames": FRAMES, "fps": FPS, "full_decode": True,
                      "elapsed_seconds": round(monotonic()-started, 2), "state": "awaiting_owner",
                      "actual_motion_verified": False, "owner_approved": False,
                      "publication_authorized": False}
            write(root/"result.json", result)
            return result
    except Exception:
        logger.exception("LTX motion trial stopped; preserve evidence")
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "cache", "output"):
        parser.add_argument(name)
    os.umask(0o077)
    logging.basicConfig(level=logging.INFO)
    try:
        print(json.dumps(run(**vars(parser.parse_args())), indent=2))
    except (MacBookSlotBusy, AdmissionDeferred):
        print(json.dumps({"state": "deferred", "reason": "resource_busy"}))
        raise SystemExit(75)
