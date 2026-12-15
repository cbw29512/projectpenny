"""Verify retained FLUX trial evidence and compare only controlled step changes."""
import argparse
from hashlib import sha256
import json
import logging
import math
from pathlib import Path

from scripts.print_story_contract import read_record

logger = logging.getLogger(__name__)
INPUTS = ("job_sha256", "source_report_sha256", "composition_sha256",
          "anchor_sha256", "model", "revision", "mflux", "asset", "seed",
          "anchor_status")
FILES = {"anchor.png": "anchor_sha256", "composition.png": "composition_sha256",
         "candidate.png": "candidate_sha256", "preview.jpg": "preview_sha256"}


def digest(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 8 * 1024**2:
        raise ValueError(f"Missing or oversized evidence: {path.name}")
    return sha256(path.read_bytes()).hexdigest()


def inspect(root):
    """Return verified records, never infer quality from technical completion."""
    try:
        root = Path(root)
        if root.is_symlink():
            raise ValueError("Symlinked trial directory")
        trial, trial_hash = read_record(root / "trial.json")
        result, _ = read_record(root / "result.json")
        if (trial["schema"] != "penny.print-reference-trial/v1"
                or result["schema"] != "penny.print-reference-result/v1"
                or result["trial_sha256"] != trial_hash
                or result["asset"] != trial["asset"]
                or result["state"] != "awaiting_owner"
                or trial["owner_approved"] is not False
                or result["owner_approved"] is not False
                or result["publication_authorized"] is not False):
            raise ValueError("Trial identity or state differs")
        for name, key in FILES.items():
            expected = trial[key] if key in trial else result[key]
            if digest(root / name) != expected:
                raise ValueError(f"Evidence changed: {name}")
        if trial.get("reference_mode") == "scene_layout":
            if digest(root/"layout.png") != trial["layout_sha256"]:
                raise ValueError("Scene layout evidence changed")
        for name in ("elapsed_seconds", "mid_gray_percent"):
            value = result[name]
            if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
                raise ValueError(f"Invalid trial metric: {name}")
        if result["mid_gray_percent"] > 100 or result["elapsed_seconds"] <= 0:
            raise ValueError("Invalid trial measurement")
        return trial, result
    except Exception:
        logger.exception("Reference trial evidence refused")
        raise


def compare(baseline, candidate):
    """Same composition, anchor, prompt, model and seed; steps alone may vary."""
    try:
        a, x = inspect(baseline)
        b, y = inspect(candidate)
        if (any(a[key] != b[key] for key in INPUTS)
                or a.get("reference_mode", "dual") != b.get("reference_mode", "dual")
                or a.get("layout_sha256") != b.get("layout_sha256")):
            raise ValueError("Different reference trial input")
        def settings(row):
            command = row["command"]
            # The run-specific input/output paths and step count are recorded
            # separately by the evidence hashes and trial parameters.
            return {flag: command[command.index(flag) + 1] for flag in
                    ("--base-model", "--prompt", "--width", "--height", "--guidance",
                     "--seed")}
        if (settings(a) != settings(b) or a["steps"] == b["steps"]
                or ("--low-ram" in a["command"]) != ("--low-ram" in b["command"])):
            raise ValueError("Not a controlled step comparison")
        return {"schema": "penny.print-reference-comparison/v1",
                "baseline_steps": a["steps"], "candidate_steps": b["steps"],
                "baseline_sha256": x["candidate_sha256"],
                "candidate_sha256": y["candidate_sha256"],
                "baseline_seconds": x["elapsed_seconds"],
                "candidate_seconds": y["elapsed_seconds"],
                "speed_ratio": round(x["elapsed_seconds"]/y["elapsed_seconds"], 3),
                "mid_gray_delta_points": round(y["mid_gray_percent"]-x["mid_gray_percent"], 2),
                "quality": "awaiting_owner", "owner_approved": False}
    except Exception:
        logger.exception("Controlled comparison refused")
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline")
    parser.add_argument("candidate", nargs="?")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    row = compare(args.baseline, args.candidate) if args.candidate else inspect(args.baseline)[1]
    print(json.dumps(row, indent=2))
