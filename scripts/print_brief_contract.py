"""Small print assignment contract for the first live text-to-product path."""
import logging

from scripts.visual_story_project import fields, ident, text, validate
from scripts.visual_story_layout import integer
from scripts.print_story_contract import image_box

logger = logging.getLogger(__name__)
KINDS = ("coloring_book", "comic_book")
LAYOUT_KEYS = ("style", "trim_width_mils", "trim_height_mils", "margin_mils")


def validate_brief(brief):
    try:
        fields(brief, ("schema", "id", "title", "audience", "objective", "kind",
                       *LAYOUT_KEYS, "pages", "panels_per_page"), "print brief")
        if brief["schema"] != "penny.print-brief/v1" or brief["kind"] not in KINDS:
            raise ValueError("Unsupported print brief")
        ident(brief["id"])
        for key, limit in (("title", 160), ("audience", 400), ("objective", 1600), ("style", 600)):
            text(brief[key], key, limit)
        w = integer(brief["trim_width_mils"], 4000, 17000)
        h = integer(brief["trim_height_mils"], 4000, 17000)
        m = integer(brief["margin_mils"], 125, 2000)
        if 2*m >= min(w, h):
            raise ValueError("No printable area")
        pages = integer(brief["pages"], 1, 6)
        panels = integer(brief["panels_per_page"], 1, 4)
        if pages * panels > 12 or (brief["kind"] == "coloring_book" and panels != 1):
            raise ValueError("Pilot exceeds twelve illustrations or coloring layout")
        return brief
    except Exception:
        logger.exception("Print brief rejected")
        raise


def check_plan(project, brief):
    """The model may invent the story, never change the owner's fixed scope."""
    try:
        validate_brief(brief)
        validate(project)
        if any(project[k] != brief[k] for k in ("id", "title", "audience")):
            raise ValueError("Project identity/title/audience differs from assignment")
        kind = brief["kind"]
        if set(project["outputs"]) != {kind}:
            raise ValueError("Produce only the requested format")
        layout = project["outputs"][kind]
        if any(layout[k] != brief[k] for k in LAYOUT_KEYS):
            raise ValueError("Owner-specified print layout differs")
        if len(layout["pages"]) != brief["pages"]:
            raise ValueError("Page count differs")
        used = []
        for page in layout["pages"]:
            if len(page["panels"]) != brief["panels_per_page"]:
                raise ValueError("Panel count differs")
            for panel in page["panels"]:
                image_box(layout, panel)
                if kind == "coloring_book" and panel["rect"] != [0, 0, 1000, 1000]:
                    raise ValueError("Coloring page must fill the printable area")
                if kind == "comic_book" and (not panel["caption"].strip()
                        or len(panel["caption"]) > 100 or any(not 32 <= ord(c) <= 126 for c in panel["caption"])):
                    raise ValueError("Use concise printable English comic captions")
                used.append(panel["asset"])
        if set(used) != {asset["id"] for asset in project["assets"]}:
            raise ValueError("Unused artwork is not permitted in the lean pilot")
        return project
    except Exception:
        logger.exception("Print plan rejected")
        raise
