"""Owner-led short-video assembly using retained local art, narration and MPT.

Plan first, then explicitly apply the exact plan digest. No new model calls,
scheduler, independent QC agent or publication authority.
"""
import argparse
from hashlib import sha256
import json
import logging
import os
from pathlib import Path
import subprocess

from penny.qc.macbook_admission import worker_slot
from scripts.inspect_private_video import inspect
from scripts.prepared_video_contract import preflight
from scripts.remux_timed_subtitles import checked_bytes, require_digest
from scripts.trial_print_reference import write

logger = logging.getLogger(__name__)
REV = "eebdcbc7eaa3fe9b9a1c6df1d2f7cc9a3a381375"
LIMITS = {"script": 16384, "audio": 64*1024**2, "captions": 65536, "image": 8*1024**2}


def identify(path, kind):
    path = Path(path)
    if not path.is_absolute() or path.resolve(strict=True) != path:
        raise ValueError("Require canonical local input")
    raw = checked_bytes(path, LIMITS[kind])
    return {"path": str(path), "sha256": sha256(raw).hexdigest(), "bytes": len(raw)}


def plan(script, speech, images, *, aspect="16:9"):
    try:
        if aspect not in ("16:9", "9:16") or not 1 <= len(images) <= 6:
            raise ValueError("Require bounded short-video inputs")
        speech = Path(speech)
        assets = [identify(path, "image") for path in images]
        if len({row["sha256"] for row in assets}) != len(assets):
            raise ValueError("Duplicate artwork bytes")
        result = {"schema": "penny.owner-short-video-plan/v1", "aspect": aspect,
                  "mpt_revision": REV, "script": identify(script, "script"),
                  "audio": identify(speech/"narration.wav", "audio"),
                  "captions": identify(speech/"captions.srt", "captions"), "images": assets,
                  "timing": preflight(script, speech, images), "motion": "image_pan_zoom",
                  "state": "planned", "owner_approved": False, "publication_authorized": False}
        return result
    except Exception:
        logger.exception("Short-video plan refused")
        raise


def fingerprint(row):
    return sha256(json.dumps(row, sort_keys=True, separators=(",", ":"),
                             allow_nan=False).encode()).hexdigest()


def copy_exact(row, kind, destination):
    raw = checked_bytes(row["path"], LIMITS[kind])
    require_digest(raw, row["sha256"])
    if len(raw) != row["bytes"]:
        raise ValueError("Input length changed")
    if kind == "image":
        from PIL import Image
        from io import BytesIO
        with Image.open(BytesIO(raw)) as image:
            if image.format != "PNG" or not all(64 <= n <= 4096 for n in image.size):
                raise ValueError("Unsupported local artwork")
            image.load()
    with destination.open("xb") as stream:
        stream.write(raw)


def execute(row, expected, output):
    try:
        require_digest(json.dumps(row, sort_keys=True, separators=(",", ":"),
                                  allow_nan=False).encode(), expected)
        root = Path(output)
        if not root.is_absolute() or root.parent.resolve(strict=True) != root.parent:
            raise ValueError("Require canonical private output parent")
        with worker_slot("penny"):
            root.mkdir(mode=0o700, exist_ok=False)
            write(root/"plan.json", row)
            inputs = root/"inputs"
            inputs.mkdir(mode=0o700)
            script = inputs/"script.json"
            copy_exact(row["script"], "script", script)
            copy_exact(row["audio"], "audio", inputs/"narration.wav")
            copy_exact(row["captions"], "captions", inputs/"captions.srt")
            images = []
            for i, source in enumerate(row["images"], 1):
                path = inputs/f"shot-{i:02d}.png"
                copy_exact(source, "image", path)
                images.append(str(path))
            if preflight(script, inputs, images) != row["timing"]:
                raise ValueError("Staged timing changed")
            rendered = root/"render"
            shell = Path(__file__).with_name("render_private_video.sh")
            subprocess.run(["/bin/bash", str(shell), "--prepared", str(inputs),
                            row["aspect"], str(script), str(rendered), *images],
                           check=True, timeout=1800)
            observed = inspect(rendered/"preview.mp4", rendered/"speech/captions.srt",
                               aspect=row["aspect"], binary_dir="/opt/homebrew/bin",
                               narration=inputs/"narration.wav")
            require_digest(checked_bytes(rendered/"speech/captions.srt", LIMITS["captions"]),
                           row["captions"]["sha256"])
            require_digest(checked_bytes(rendered/"speech/narration.wav", LIMITS["audio"]),
                           row["audio"]["sha256"])
            result = {"schema": "penny.owner-short-video-result/v1", "plan_sha256": expected,
                      "video": "render/preview.mp4", "captions": "render/speech/captions.srt",
                      "technical_inspection": observed, "motion": row["motion"],
                      "state": "awaiting_owner", "perceptual_review": "not_run",
                      "owner_approved": False, "publication_authorized": False}
            write(root/"result.json", result)
            return result
    except Exception:
        logger.exception("Short-video assembly stopped; preserve inputs and render evidence")
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("script", "speech", "output"):
        parser.add_argument(name)
    parser.add_argument("images", nargs="+")
    parser.add_argument("--aspect", choices=("16:9","9:16"), default="16:9")
    parser.add_argument("--apply-plan-sha256")
    args = parser.parse_args()
    os.umask(0o077)
    logging.basicConfig(level=logging.INFO)
    row = plan(args.script, args.speech, args.images, aspect=args.aspect)
    result = execute(row, args.apply_plan_sha256, args.output) if args.apply_plan_sha256 else {
        "plan": row, "plan_sha256": fingerprint(row)}
    print(json.dumps(result, indent=2))
