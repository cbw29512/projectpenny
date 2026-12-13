"""Pure storyboard validation and exact cumulative animation frame accounting."""
import json
from pathlib import Path
import logging

logger = logging.getLogger(__name__)
RATE = 24000
FPS = 12


def frame_count(start, samples):
    try:
        if type(start) is not int or type(samples) is not int or start < 0 or samples <= 0:
            raise ValueError("Invalid sample interval")
        # Quantize cumulative endpoints instead of rounding each scene independently.
        count = ((start+samples)*FPS+RATE-1)//RATE-(start*FPS+RATE-1)//RATE
        if not 1 <= count <= FPS*90:
            raise ValueError("Scene duration outside bounds")
        return count
    except Exception:
        logger.exception("Animation frame budget refused")
        raise


def _unique_object(pairs):
    # Duplicate JSON keys are ambiguous; never silently select the last value.
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate storyboard key: {key}")
        result[key] = value
    return result


def _story(path):
    with Path(path).open("rb") as src:
        raw=src.read(65537)
    if len(raw)>65536:
        raise ValueError("Story exceeds input limit")
    row = json.loads(raw, object_pairs_hook=_unique_object)
    # Validate the complete render input before creating any output directory.
    if (not isinstance(row, dict)
            or row.get("schema") != "penny.animated-story/v1"
            or row.get("fiction") is not True
            or not isinstance(row.get("title"), str)
            or not row["title"].strip()
            or not isinstance(row.get("scenes"), list)
            or not 8 <= len(row["scenes"]) <= 50):
        raise ValueError("Invalid original fictional story")
    for index, scene in enumerate(row["scenes"], 1):
        if (not isinstance(scene, dict)
                or set(scene) != {"title", "location", "action", "narration"}
                or any(not isinstance(value, str) for value in scene.values())
                or scene["location"] not in {"home", "street", "cafe", "office", "shop", "court", "news"}
                or scene["action"] not in {"wake", "walk", "talk", "react", "phone"}
                or not 1 <= len(scene["title"].strip()) <= 45
                or len(scene["title"]) > 45
                or not 40 <= len(scene["narration"].strip()) <= 1200
                or len(scene["narration"]) > 1200):
            raise ValueError(f"Unsupported scene {index}")
    return row


def story(path):
    try:
        return _story(path)
    except Exception:
        logger.exception("Storyboard refused")
        raise
