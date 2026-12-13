"""Explicit shot edit decisions bound to local motion and art evidence."""
from hashlib import sha256
import json
import logging
from pathlib import Path

if __package__:
    from .cinematic_shot_graph import load_plan
    from .selected_shot_artwork import selected
    from .generate_motion_candidate import inspect_clip
    from .inspect_animated_video import digest
else:
    from cinematic_shot_graph import load_plan
    from selected_shot_artwork import selected
    from generate_motion_candidate import inspect_clip
    from inspect_animated_video import digest

logger = logging.getLogger(__name__)
FPS = 24


def read_json(path):
    try:
        with Path(path).open("rb") as src:
            raw = src.read(262145)
        if len(raw) > 262144:
            raise ValueError("Edit evidence exceeds size limit")
        return json.loads(raw)
    except Exception:
        logger.exception("Cannot read edit evidence")
        raise


def timeline(plan_path, manifest, frames):
    try:
        plan = load_plan(plan_path)
        data = read_json(manifest)
        shots = [s["id"] for s in plan["shots"] if s["scene"] == 1]
        rows = data["shots"]
        if (data["schema"] != "penny.opening-edit/v1"
                or data["plan_sha256"] != sha256(Path(plan_path).read_bytes()).hexdigest()
                or [row["shot"] for row in rows] != shots):
            raise ValueError("Edit must contain every opening shot in order")
        if any(type(row["frames"]) is not int or not 1 <= row["frames"] <= 121
               or type(row["start_frame"]) is not int or row["start_frame"] < 0
               or row["start_frame"] + row["frames"] > 121 for row in rows):
            raise ValueError("Edit exceeds available motion; no freeze/loop fallback")
        if sum(row["frames"] for row in rows) != frames:
            raise ValueError("Edit duration must match mastered voice")
        return rows
    except Exception:
        logger.exception("Opening edit rejected")
        raise


def checked_clips(plan_path, artwork, manifest, frames):
    try:
        rows = timeline(plan_path, manifest, frames)
        result = []
        for row in rows:
            selected(plan_path, artwork, row["shot"], row["artwork_sha256"])
            root = Path(row["motion_directory"]).resolve(strict=True)
            report = read_json(root / "report.json")
            clip = root / "candidate.mp4"
            if (report["schema"] != "penny.motion-candidate/v1"
                    or report["shot"] != row["shot"]
                    or report["artwork_sha256"] != row["artwork_sha256"]
                    or report["full_decode"] is not True
                    or report["video_sha256"] != row["video_sha256"]
                    or digest(clip) != row["video_sha256"]):
                raise ValueError("Motion evidence does not match selected shot")
            inspect_clip(clip)
            result.append((row, clip))
        return result
    except Exception:
        logger.exception("Motion edit evidence rejected")
        raise
