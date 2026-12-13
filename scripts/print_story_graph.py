"""Reuse native SDXL graph for comic panels and coloring illustrations."""
import logging
from scripts.cinematic_shot_graph import workflow
from scripts.print_story_contract import image_box, native_size

logger = logging.getLogger(__name__)
LINE_DIRECTION = ("Black ink outlines on pure white, clean closed contours, generous "
                  "fillable areas, no tonal shading, no crosshatching, no gray fills, "
                  "no lettering, no page border. Original coloring book illustration.")
LINE_NEGATIVE = ", color fills, gray shading, gradients, hatching, black background"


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
            graph["3"]["inputs"]["text"] += LINE_NEGATIVE
        return graph, (w, h)
    except Exception:
        logger.exception("Print graph refused")
        raise
