"""Find an exact completed motion checkpoint before launching inference."""
import logging
from pathlib import Path

from scripts.export_motion_previews import verified, NAME

logger = logging.getLogger(__name__)


def settings(command):
    # Only run-local source and destination paths vary between equivalent runs.
    normalized = list(command)
    for flag in ("--image", "--output"):
        normalized[normalized.index(flag)+1] = "<run-local>"
    return normalized


def reusable(parent, expected):
    try:
        matches = []
        for directory in sorted(Path(parent).iterdir(), reverse=True):
            if not NAME.fullmatch(directory.name) or directory.is_symlink() or not directory.is_dir():
                continue
            if not (directory/"result.json").is_file():
                continue
            try:
                trial, result, _ = verified(directory)
                if (all(trial.get(key) == value for key, value in expected.items() if key != "command")
                        and settings(trial["command"]) == settings(expected["command"])):
                    matches.append((directory, result))
            except Exception:
                logger.warning("Unusable motion checkpoint %s", directory.name, exc_info=True)
        if len({result["video_sha256"] for _, result in matches}) > 1:
            raise ValueError("Equivalent completed trials disagree; owner review required")
        return matches[0] if matches else None
    except Exception:
        logger.exception("Motion checkpoint discovery failed")
        raise
