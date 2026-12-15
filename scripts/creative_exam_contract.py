"""Common creative assignment; structural checks only, never creative approval."""
import logging

from scripts.visual_story_project import validate

logger = logging.getLogger(__name__)
BRIEF = (
    "Create an original family-friendly story about a small mechanical gardener "
    "who saves a wilting garden. One recurring visible character, a clear beginning, "
    "problem and resolution. Create one shared visual story project with all three "
    "outputs: 3 coloring interior pages, 2 comic pages with 2 panels each, "
    "and 3 narrated video shots. Use US Letter coloring trim (8500 x 11000 mils), "
    "500 mil margins; comic trim 6625 x 10250 mils, 375 mil margins. "
    "Coloring pages: unique full-page line art, white background, closed outlines, "
    "no captions. Comic: distinct panels with captions and nonoverlapping geometry. "
    "Video: one consistent visible character in each shot, unique assets, narration, "
    "camera and subject motion. Share story beats and character descriptions across "
    "formats. No copyrighted franchise, external assets, publication or spending. "
    "Return only the JSON project, matching the supplied schema example. "
    "The example is a shape reference, not a story to copy."
)
COUNTS = {"coloring_book": 3, "comic_book": 2, "comic_video": 3}


def check_project(project):
    """Reuse the canonical validator, then enforce this exact assignment."""
    try:
        validate(project)
        outputs = project["outputs"]
        if set(outputs) != set(COUNTS) or len(project["characters"]) != 1:
            raise ValueError("Require all three formats and exactly one character")
        for kind, count in COUNTS.items():
            spec = outputs[kind]
            if kind == "comic_video":
                if len(spec["shots"]) != count:
                    raise ValueError("Expected three video shots")
                continue
            if len(spec["pages"]) != count:
                raise ValueError("Wrong print page count")
            dims = (8500, 11000, 500) if kind == "coloring_book" else (6625, 10250, 375)
            if tuple(spec[k] for k in ("trim_width_mils", "trim_height_mils", "margin_mils")) != dims:
                raise ValueError("Wrong print dimensions")
            for page in spec["pages"]:
                panels = page["panels"]
                if kind == "coloring_book" and panels[0]["rect"] != [0, 0, 1000, 1000]:
                    raise ValueError("Coloring illustration must fill printable area")
                if kind == "comic_book" and (len(panels) != 2 or any(not p["caption"].strip() for p in panels)):
                    raise ValueError("Require two captioned comic panels")
        character = project["characters"][0]["id"]
        if any(a["characters"] != [character] for a in project["assets"]):
            raise ValueError("Every asset must retain the same visible character")
        return project
    except Exception:
        logger.exception("Creative assignment rejected")
        raise
