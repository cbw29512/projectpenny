"""Standalone read-only exporter for completed garden motion trials over SSH."""
import base64
from hashlib import sha256
import json
import logging
from pathlib import Path
import re
import sys

logger = logging.getLogger(__name__)
NAME = re.compile(r"ltx-garden-motion-(?:01|plant-line|bloom-line|[0-9]{8}T[0-9]{6}Z)")
NARRATED = re.compile(r"garden-narrated-motion-(?:01|plant-line|bloom-line|[0-9]{8}T[0-9]{6}Z)")
STORY = re.compile(r"garden-motion-story-(?:01|[0-9]{8}T[0-9]{6}Z)")
if __package__:
    from scripts.verify_story_preview import story_video
HASH = re.compile(r"[0-9a-f]{64}")
MAX_CLIP = 8*1024**2
MAX_BATCH = 2


def read(path, limit):
    if path.is_symlink() or not path.is_file():
        raise ValueError("Missing or unsafe motion artifact")
    with path.open("rb") as stream:
        raw = stream.read(limit+1)
    if not 0 < len(raw) <= limit:
        raise ValueError("Motion artifact exceeds limit")
    return raw


def verified(directory):
    """Verify retained bytes; technical completion is not creative approval."""
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError("Unsafe motion directory")
    raw = read(directory/"trial.json", 65536)
    trial = json.loads(raw)
    result = json.loads(read(directory/"result.json", 65536))
    if (trial["schema"] != "penny.ltx-motion-trial/v1"
            or result["schema"] != "penny.ltx-motion-result/v1"
            or result["trial_sha256"] != sha256(raw).hexdigest()
            or result["state"] != "awaiting_owner" or result["full_decode"] is not True
            or any(row[key] is not False for row in (trial, result)
                   for key in ("owner_approved", "publication_authorized"))):
        raise ValueError("Incompatible motion evidence")
    if sha256(read(directory/"source.png", MAX_CLIP)).hexdigest() != trial["source_sha256"]:
        raise ValueError("Motion source differs")
    clip = read(directory/"candidate.mp4", MAX_CLIP)
    if sha256(clip).hexdigest() != result["video_sha256"] or clip[4:8] != b"ftyp":
        raise ValueError("Motion output differs")
    return trial, result, clip


def verified_narrated(directory):
    """Validate the assembled preview and its immutable staged inputs."""
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError("Unsafe narrated preview directory")
    root = directory/"final"
    if root.is_symlink() or not root.is_dir():
        raise ValueError("Unsafe final directory")
    result = json.loads(read(root/"result.json", 65536))
    plan = json.loads(read(root/"plan.json", 65536))
    canonical = json.dumps(plan, sort_keys=True, separators=(",", ":"),
                           allow_nan=False).encode()
    checked = result["technical_inspection"]
    if (result["schema"] != "penny.motion-narration-result/v1"
            or plan["schema"] != "penny.motion-narration-plan/v1"
            or result["plan_sha256"] != sha256(canonical).hexdigest()
            or result["state"] != "awaiting_owner" or result["video"] != "preview.mp4"
            or result["source_video_sha256"] != plan["video_sha256"]
            or checked["schema"] != "penny.owner-media-inspection/v1"
            or checked["status"] != "passed" or checked["full_decode"] is not True
            or checked["production_authorized"] is not False
            or [checked["width"], checked["height"]] != plan["output_size"]
            or any(row[key] is not False for row in (result, plan)
                   for key in ("owner_approved", "publication_authorized"))):
        raise ValueError("Incompatible narrated motion evidence")
    for name, expected, limit in (
            ("source.mp4", plan["video_sha256"], MAX_CLIP),
            ("script.json", plan["script"]["sha256"], 16384),
            ("narration.wav", plan["audio"]["sha256"], 64*1024**2),
            ("captions.srt", plan["captions"]["sha256"], 65536)):
        if sha256(read(root/name, limit)).hexdigest() != expected:
            raise ValueError("Staged narrated input differs: "+name)
    if checked["captions_sha256"] != plan["captions"]["sha256"]:
        raise ValueError("Narrated caption inspection differs")
    clip = read(root/"preview.mp4", MAX_CLIP)
    if sha256(clip).hexdigest() != checked["video_sha256"] or clip[4:8] != b"ftyp":
        raise ValueError("Narrated video differs")
    return checked["video_sha256"], clip


def export(root, existing):
    try:
        root = Path(root)
        if not root.is_dir() or root.resolve() != root:
            raise ValueError("Require canonical deliverables directory")
        if (type(existing) is not list or len(existing) > 1024
                or any(type(x) is not str or not HASH.fullmatch(x) for x in existing)):
            raise ValueError("Invalid known motion hashes")
        seen, rows, refused = set(existing), [], []
        for directory in sorted(root.iterdir(), reverse=True):
            narrated = NARRATED.fullmatch(directory.name)
            story = STORY.fullmatch(directory.name)
            if (not (story or narrated or NAME.fullmatch(directory.name)) or directory.is_symlink()
                    or not directory.is_dir()):
                continue
            completion = directory/"final/result.json" if narrated else directory/"result.json"
            if not completion.is_file():
                continue
            try:
                if story:
                    digest, clip = story_video(directory, read, MAX_CLIP)
                elif narrated:
                    digest, clip = verified_narrated(directory)
                else:
                    _, result, clip = verified(directory)
                    digest = result["video_sha256"]
                if digest in seen:
                    continue
                seen.add(digest)
                rows.append({"trial": directory.name, "sha256": digest,
                             "data": base64.b64encode(clip).decode("ascii")})
                if len(rows) == MAX_BATCH:
                    break
            except Exception:
                logger.exception("Motion preview refused: %s", directory.name)
                refused.append(directory.name)
        return {"schema": "penny.motion-preview-batch/v1", "previews": rows, "refused": refused}
    except Exception:
        logger.exception("Motion export stopped")
        raise


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print(json.dumps(export(Path.home()/"Penny/Deliverables", json.loads(sys.argv[1])),
                     separators=(",", ":")))
