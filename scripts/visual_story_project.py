"""Validate the shared project data before any media generation or export."""
import json
import logging
from pathlib import Path
import re

from penny.qc.ollama_transport import strict_json

logger = logging.getLogger(__name__)
FORMATS = ("coloring_book", "comic_book", "comic_video")
MAX_BYTES = 512 * 1024


def text(value, label, limit=2000, *, empty=False):
    if (type(value) is not str or len(value) > limit
            or (not empty and not value.strip())):
        raise ValueError(f"Invalid {label}")
    return value


def ident(value):
    if type(value) is not str or not re.fullmatch(r"[a-z][a-z0-9-]{0,39}", value):
        raise ValueError("Invalid project identifier")
    return value


def fields(row, keys, label):
    if type(row) is not dict or set(row) != set(keys):
        raise ValueError(f"Unexpected {label} fields")


def indexed(rows, label, limit, keys):
    if type(rows) is not list or not 1 <= len(rows) <= limit:
        raise ValueError(f"Invalid {label} count")
    result = {}
    for row in rows:
        fields(row, keys, label)
        key = ident(row["id"])
        if key in result:
            raise ValueError(f"Duplicate {label} ID")
        result[key] = row
    return result


def references(values, inventory, label):
    if (type(values) is not list or any(type(v) is not str for v in values)
            or len(values) != len(set(values)) or any(v not in inventory for v in values)):
        raise ValueError(f"Invalid {label} references")


def validate(project):
    try:
        fields(project, ("schema", "id", "title", "audience", "characters",
                         "environments", "props", "beats", "assets", "outputs"), "project")
        if project["schema"] != "penny.visual-story/v1":
            raise ValueError("Unknown visual story schema")
        ident(project["id"])
        text(project["title"], "title", 160)
        text(project["audience"], "audience", 400)
        cast = indexed(project["characters"], "character", 24, ("id", "description", "continuity"))
        rooms = indexed(project["environments"], "environment", 50, ("id", "description"))
        props = project["props"]
        if type(props) is not list:
            raise ValueError("Invalid props")
        props = indexed(props, "prop", 100, ("id", "description")) if props else {}
        for row in (*cast.values(), *rooms.values(), *props.values()):
            text(row["description"], "visual description")
        for row in cast.values():
            text(row["continuity"], "character continuity")
        beats = indexed(project["beats"], "beat", 100, ("id", "story"))
        for row in beats.values():
            text(row["story"], "story beat")
        assets = indexed(project["assets"], "asset", 200,
                         ("id", "beat", "characters", "environment", "props", "prompt", "style"))
        for row in assets.values():
            if row["beat"] not in beats or row["environment"] not in rooms:
                raise ValueError("Asset references unknown beat or environment")
            references(row["characters"], cast, "character")
            references(row["props"], props, "prop")
            text(row["prompt"], "asset prompt")
            if row["style"] not in ("line_art", "color_comic"):
                raise ValueError("Unsupported asset style")
        outputs = project["outputs"]
        if type(outputs) is not dict or not outputs or not set(outputs).issubset(FORMATS):
            raise ValueError("Unsupported product output")
        from scripts.visual_story_layout import validate_output
        for kind, output in outputs.items():
            validate_output(kind, output, assets, cast, beats)
        return project
    except Exception:
        logger.exception("Visual story project rejected")
        raise


def load(path):
    try:
        with Path(path).open("rb") as src:
            raw = src.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise ValueError("Visual story exceeds input limit")
        return validate(strict_json(raw)), raw
    except Exception:
        logger.exception("Cannot load visual story")
        raise
