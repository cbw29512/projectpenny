"""Verify exact chosen artwork, bound to its generating shot plan."""
from hashlib import sha256
from io import BytesIO
import json
import logging
from pathlib import Path
import re

logger = logging.getLogger(__name__)


def selected(plan_path, artwork, shot_id, digest):
    try:
        if not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise ValueError("An explicit selected image SHA-256 is required")
        root = Path(artwork)
        with (root / "report.json").open("rb") as src:
            raw_report = src.read(262145)
        if len(raw_report) > 262144:
            raise ValueError("Oversized artwork report")
        report = json.loads(raw_report)
        if (report["schema"] != "penny.opening-artwork/v1"
                or report["plan_sha256"] != sha256(Path(plan_path).read_bytes()).hexdigest()):
            raise ValueError("Artwork belongs to another shot plan")
        rows = [row for row in report["candidates"]
                if row["shot"] == shot_id and row["sha256"] == digest]
        if len(rows) != 1:
            raise ValueError("Selection must identify exactly one reported shot candidate")
        name = rows[0]["file"]
        if not re.fullmatch(re.escape(shot_id) + r"-[12]\.png", name):
            raise ValueError("Unsafe or mismatched artwork filename")
        path = root / name
        if path.is_symlink() or not path.is_file():
            raise ValueError("Missing or symlinked artwork")
        with path.open("rb") as src:
            raw = src.read(32 * 1024 * 1024 + 1)
        if len(raw) > 32 * 1024 * 1024 or sha256(raw).hexdigest() != digest:
            raise ValueError("Selected artwork bytes differ from report")
        from PIL import Image
        with Image.open(BytesIO(raw)) as image:
            if image.format != "PNG" or image.size != (report["width"], report["height"]):
                raise ValueError("Invalid selected PNG")
            image.load()
        return raw
    except Exception:
        logger.exception("Artwork selection rejected")
        raise
