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
# Only the known pilot workspaces and existing timestamped reference trials
# may be exported. A preview name is not a path supplied by the remote caller.
LEGACY = re.compile(r"(?:watering-ref|anchor-only)-[0-9]{8}T[0-9]{6}Z")
NAME = re.compile(r"(?:watering-ref|anchor-only)-[0-9]{8}T[0-9]{6}Z|"
                  r"step-plant-line-(?:8|12|16|20)|plant-composition-v2|"
                  r"continuity-(?:plant|bloom)-line")
CONTINUITY = ("plant-line", "bloom-line")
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


def sources(root):
    """Discover fixed review locations without scanning other deliverables."""
    rows = [(p.name,p) for p in root.iterdir() if NAME.fullmatch(p.name)
            and not p.name.startswith("continuity-")]
    continuity = root.parent/"continuity-story-01"
    if continuity.is_dir() and continuity.resolve() == continuity:
        rows.extend(("continuity-"+asset,continuity/asset) for asset in CONTINUITY)
    return sorted(rows,reverse=True)


def check_revision(name, directory, trial, result):
    """New review previews must refer to the retained candidate and comparison."""
    if LEGACY.fullmatch(name):
        return
    asset = "bloom-line" if name == "continuity-bloom-line" else "plant-line"
    if (trial["asset"] != asset or trial["owner_approved"] is not False
            or sha256(read(directory/"candidate.png",8*1024**2)).hexdigest() != result["candidate_sha256"]):
        raise ValueError("Review candidate identity differs")
    if name.startswith("continuity-"):
        if trial["steps"] != 28:
            raise ValueError("Unexpected baseline steps")
        return
    # Comparisons are written after render completion. The caller skips
    # unfinished comparisons rather than repeatedly refusing active work.
    comparison = json.loads(read(directory/"comparison.json",65536))
    if (comparison["candidate_sha256"] != result["candidate_sha256"]
            or comparison["owner_approved"] is not False):
        raise ValueError("Comparison candidate differs")
    if name.startswith("step-"):
        if (comparison["schema"] != "penny.print-reference-comparison/v1"
                or comparison["candidate_steps"] != int(name.rsplit("-",1)[1])
                or comparison["candidate_steps"] != trial["steps"]
                or comparison["baseline_steps"] != 28
                or comparison["quality"] != "awaiting_owner"):
            raise ValueError("Step comparison differs")
    elif (comparison["schema"] != "penny.garden-composition-result/v1"
            or trial["steps"] != 28
            or comparison["preview_sha256"] != result["preview_sha256"]
            or comparison["state"] != "awaiting_owner"
            or comparison["publication_authorized"] is not False):
        raise ValueError("Composition comparison differs")


def export(root, existing):
    try:
        if type(existing) is not list or len(existing) > 1024 or any(
                type(name) is not str or not NAME.fullmatch(name) for name in existing):
            raise ValueError("Invalid known preview list")
        root = Path(root)
        if not root.is_dir() or root.resolve() != root:
            raise ValueError("Require canonical pilot trial directory")
        rows, refused = [], []
        for name,directory in sources(root):
            if (not NAME.fullmatch(name) or name in existing or directory.is_symlink()
                    or not directory.is_dir() or not (directory/"result.json").is_file()):
                continue
            if (name.startswith(("step-","plant-composition-"))
                    and not (directory/"comparison.json").is_file()):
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
                check_revision(name,directory,trial,result)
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
