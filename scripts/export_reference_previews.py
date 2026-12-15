"""Export a bounded batch of completed garden-pilot previews to the owner NAS.

Run as the existing MacBook account over pinned SSH. No writes or inference.
"""
import base64
from hashlib import sha256
import json
import logging
from pathlib import Path
import re
import sys

logger = logging.getLogger(__name__)
NAME = re.compile(r"(?:watering-ref|anchor-only)-[0-9]{8}T[0-9]{6}Z")
MAX_PREVIEW = 2 * 1024**2
MAX_BATCH = 4


def read(path, maximum):
    if path.is_symlink() or not path.is_file():
        raise ValueError("Unsafe preview source")
    with path.open("rb") as stream:
        raw = stream.read(maximum + 1)
    if not raw or len(raw) > maximum:
        raise ValueError("Preview source outside size limit")
    return raw


def export(root, existing):
    try:
        if type(existing) is not list or len(existing) > 1024 or any(
                type(name) is not str or not NAME.fullmatch(name) for name in existing):
            raise ValueError("Invalid known preview list")
        root = Path(root)
        if not root.is_dir() or root.resolve() != root:
            raise ValueError("Require canonical pilot trial directory")
        rows, refused = [], []
        for directory in sorted(root.iterdir(), reverse=True):
            name = directory.name
            if (not NAME.fullmatch(name) or name in existing or directory.is_symlink()
                    or not directory.is_dir() or not (directory/"result.json").is_file()):
                continue
            try:
                trial_raw = read(directory/"trial.json", 512*1024)
                trial = json.loads(trial_raw)
                result = json.loads(read(directory/"result.json", 512*1024))
                if (trial["schema"] != "penny.print-reference-trial/v1"
                        or result["schema"] != "penny.print-reference-result/v1"
                        or result["trial_sha256"] != sha256(trial_raw).hexdigest()
                        or result["asset"] != trial["asset"]
                        or result["state"] != "awaiting_owner"
                        or result["owner_approved"] is not False
                        or result["publication_authorized"] is not False):
                    raise ValueError("Incomplete or incompatible trial")
                raw = read(directory/"preview.jpg", MAX_PREVIEW)
                if sha256(raw).hexdigest() != result["preview_sha256"]:
                    raise ValueError("Preview bytes differ from result")
                rows.append({"trial": name, "sha256": result["preview_sha256"],
                             "data": base64.b64encode(raw).decode("ascii")})
                if len(rows) == MAX_BATCH:
                    break
            except Exception:
                logger.exception("Preview refused: %s", name)
                refused.append(name)
        return {"schema": "penny.preview-batch/v1", "previews": rows, "refused": refused}
    except Exception:
        logger.exception("Preview export stopped")
        raise


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    root = Path.home()/"Penny/Deliverables/print-production/garden-robots-pilot/reference-trials"
    # The owner-side caller passes a bounded JSON list as a single argument.
    print(json.dumps(export(root, json.loads(sys.argv[1])), separators=(",", ":")))
