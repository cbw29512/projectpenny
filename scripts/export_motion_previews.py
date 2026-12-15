"""Standalone read-only exporter for completed garden motion trials over SSH."""
import base64
from hashlib import sha256
import json
import logging
from pathlib import Path
import re
import sys

logger = logging.getLogger(__name__)
NAME = re.compile(r"ltx-garden-motion-(?:01|[0-9]{8}T[0-9]{6}Z)")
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
            if (not NAME.fullmatch(directory.name) or directory.is_symlink()
                    or not directory.is_dir() or not (directory/"result.json").is_file()):
                continue
            try:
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
