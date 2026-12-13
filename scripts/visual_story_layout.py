"""Shared print and video layout validation, independent of renderers."""
import logging
from scripts.visual_story_project import fields, text

logger = logging.getLogger(__name__)


def integer(value, minimum, maximum):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError("Invalid layout integer")
    return value


def rectangle(rect):
    # Integer thousandths of the printable area; no float rounding ambiguity.
    if type(rect) is not list or len(rect) != 4:
        raise ValueError("Expected x,y,width,height")
    x, y, w, h = rect
    integer(x, 0, 999)
    integer(y, 0, 999)
    integer(w, 1, 1000)
    integer(h, 1, 1000)
    if x + w > 1000 or y + h > 1000:
        raise ValueError("Panel extends outside printable area")
    return x, y, w, h


def overlap(a, b):
    return (a[0] < b[0] + b[2] and b[0] < a[0] + a[2]
            and a[1] < b[1] + b[3] and b[1] < a[1] + a[3])


def validate_output(kind, output, assets, cast, beats):
    try:
        if kind == "comic_video":
            fields(output, ("style", "anchor_asset", "shots"), kind)
            text(output["style"], "video style")
            shots = output["shots"]
            if type(shots) is not list or not 1 <= len(shots) <= 100:
                raise ValueError("Invalid shot count")
            used = set()
            for shot in shots:
                fields(shot, ("asset", "narration", "camera", "subject_motion"), "shot")
                key = shot["asset"]
                if key in used or key not in assets or assets[key]["style"] != "color_comic":
                    raise ValueError("Invalid or repeated video asset")
                used.add(key)
                for field in ("narration", "camera", "subject_motion"):
                    text(shot[field], field)
            anchor = output["anchor_asset"]
            if anchor not in used or not assets[anchor]["characters"]:
                raise ValueError("Video anchor must be a planned character asset")
            return
        fields(output, ("style", "trim_width_mils", "trim_height_mils",
                        "margin_mils", "pages"), kind)
        text(output["style"], "book style")
        w = integer(output["trim_width_mils"], 4000, 17000)
        h = integer(output["trim_height_mils"], 4000, 17000)
        margin = integer(output["margin_mils"], 125, 2000)
        if 2 * margin >= min(w, h):
            raise ValueError("No printable area")
        pages = output["pages"]
        if type(pages) is not list or not 1 <= len(pages) <= 200:
            raise ValueError("Invalid book page count")
        used = set()
        for page in pages:
            fields(page, ("panels",), "page")
            panels = page["panels"]
            if type(panels) is not list or not 1 <= len(panels) <= 8:
                raise ValueError("Invalid panel count")
            if kind == "coloring_book" and len(panels) != 1:
                raise ValueError("Coloring pages require one illustration")
            rects = []
            for panel in panels:
                fields(panel, ("asset", "rect", "caption"), "panel")
                key = panel["asset"]
                expected = "line_art" if kind == "coloring_book" else "color_comic"
                if key in used or key not in assets or assets[key]["style"] != expected:
                    raise ValueError("Invalid or repeated book asset")
                used.add(key)
                rect = rectangle(panel["rect"])
                if any(overlap(rect, other) for other in rects):
                    raise ValueError("Overlapping panel geometry")
                rects.append(rect)
                text(panel["caption"], "caption", 500, empty=True)
                if kind == "coloring_book" and panel["caption"]:
                    raise ValueError("Coloring interior must not contain captions")
    except Exception:
        logger.exception("Product layout rejected: %s", kind)
        raise
