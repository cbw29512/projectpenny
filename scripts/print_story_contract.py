"""Resolve exact compiler output and geometry for both printable formats."""
from hashlib import sha256
import logging
from pathlib import Path
import math

from penny.qc.ollama_transport import strict_json
from scripts.visual_story_layout import validate_output
from scripts.visual_story_project import ident, fields, text, indexed

logger = logging.getLogger(__name__)


def read_record(path):
    with Path(path).open("rb") as src:
        raw = src.read(512 * 1024 + 1)
    if len(raw) > 512 * 1024:
        raise ValueError("Print record exceeds byte limit")
    return strict_json(raw), sha256(raw).hexdigest()


def load_job(directory, kind):
    try:
        if kind not in ("coloring_book", "comic_book"):
            raise ValueError("Unknown print output")
        root = Path(directory).resolve(strict=True)
        name = kind + ".json"
        manifest, _ = read_record(root / "manifest.json")
        job, digest = read_record(root / name)
        if (manifest["schema"] != "penny.story-job-set/v1"
                or manifest["jobs"][name] != digest
                or job["schema"] != "penny.story-print-job/v1"
                or job["project_sha256"] != manifest["project_sha256"]
                or job["kind"] != kind):
            raise ValueError("Print job differs from compiler manifest")
        cast = indexed(job["characters"], "character", 24, ("id", "description", "continuity"))
        assets = indexed(job["assets"], "asset", 200,
                         ("id", "beat", "characters", "environment", "props", "prompt", "style"))
        validate_output(kind, job["layout"], assets, cast, {})
        expected = [p["asset"] for page in job["layout"]["pages"] for p in page["panels"]]
        if expected != list(assets):
            raise ValueError("Asset order differs from layout")
        for row in assets.values():
            text(row["prompt"], "asset prompt", 8000)
            if any(c not in cast for c in row["characters"]):
                raise ValueError("Unknown character in print asset")
        return job, digest
    except Exception:
        logger.exception("Print job refused")
        raise


def panel_box(layout, panel):
    # Coordinates in PDF points, converted from top-left layout to bottom-left PDF.
    w, h, margin = (layout[k] * 72 / 1000 for k in
                    ("trim_width_mils", "trim_height_mils", "margin_mils"))
    x, y, rw, rh = (n / 1000 for n in panel["rect"])
    pw, ph = w - 2 * margin, h - 2 * margin
    return (margin + x * pw, h - margin - (y + rh) * ph, rw * pw, rh * ph)


def image_box(layout, panel):
    x, y, w, h = panel_box(layout, panel)
    # Reserve caption space instead of overlaying generated artwork.
    band = 42 if panel["caption"] else 0
    if w < 36 or h - band < 36:
        raise ValueError("Panel too small for illustration/caption")
    return x, y + band, w, h - band


def native_size(w, h):
    # SDXL trial resolution near 1 megapixel; do not claim 300 DPI from metadata.
    scale = math.sqrt(1048576 / (w * h))
    return tuple(max(512, min(1536, round(n * scale / 64) * 64)) for n in (w, h))


def placement(box, width, height):
    x, y, w, h = box
    scale = min(w / width, h / height)
    dw, dh = width * scale, height * scale
    return (x + (w - dw) / 2, y + (h - dh) / 2, dw, dh), 72 / scale
