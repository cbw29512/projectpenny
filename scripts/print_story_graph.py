"""Reuse native SDXL graph for comic panels and coloring illustrations."""
import logging
from scripts.cinematic_shot_graph import workflow
from scripts.print_story_contract import image_box, native_size

logger = logging.getLogger(__name__)
LINE_DIRECTION = ("Children’s coloring book, simple black contour line drawing on pure white, "
                  "large empty white regions, closed bold outlines, sparse background, "
                  "clear silhouette, full subject visible.")
LINE_NEGATIVE = ("blurry, low resolution, extra limbs, text, watermark, logo, photograph, "
                 "color fills, gray shading, gradients, hatching, crosshatching, stippling, "
                 "solid black fills, black background, shadows, busy background, cropped subject")


def print_graph(job, asset, panel, checkpoint, seed, prefix):
    try:
        cast = {c["id"]: c for c in job["characters"]}
        description = "; ".join(cast[key]["description"] + ". " + cast[key]["continuity"]
                                for key in asset["characters"])
        style = job["layout"]["style"]
        if asset["style"] == "line_art":
            style += ". " + LINE_DIRECTION
        plan = {"style": style, "character": {"description": description}}
        shot = {"prompt": asset["prompt"], "character_visible": bool(description)}
        graph = workflow(plan, shot, checkpoint, seed, prefix)
        w, h = native_size(*image_box(job["layout"], panel)[2:])
        graph["4"]["inputs"].update(width=w, height=h)
        if asset["style"] == "line_art":
            # Prioritize the actual character and action. The cinematic
            # negative prompt discourages flat vector art; that is not
            # appropriate for a children's coloring illustration.
            graph["2"]["inputs"]["text"] = ". ".join(
                part for part in (LINE_DIRECTION, description, asset["prompt"],
                                  job["layout"]["style"]) if part)
            graph["3"]["inputs"]["text"] = LINE_NEGATIVE
        return graph, (w, h)
    except Exception:
        logger.exception("Print graph refused")
        raise
