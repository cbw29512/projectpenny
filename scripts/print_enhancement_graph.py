"""Bounded model-based print enhancement; preserve source provenance."""
import logging
from scripts.print_story_contract import placement
from scripts.export_story_interior import TARGET_DPI

logger = logging.getLogger(__name__)
MAX_PIXELS = 36_000_000
MAX_SIDE = 6144


def scale_needed(box, width, height):
    try:
        _, dpi = placement(box, width, height)
        return TARGET_DPI / dpi
    except Exception:
        logger.exception("Cannot calculate required print enhancement")
        raise


def validate_size(source, enhanced, box):
    try:
        w, h = source
        ew, eh = enhanced
        if (any(type(v) is not int or v <= 0 for v in (w,h,ew,eh))
                or max(ew,eh)>MAX_SIDE or ew*eh>MAX_PIXELS
                or ew <= w or eh <= h or ew*h != eh*w):
            raise ValueError("Enhanced image changes aspect or exceeds bounded resolution")
        _,dpi=placement(box,ew,eh)
        if dpi < TARGET_DPI:
            raise ValueError("Enhancement does not reach required print pixel density")
        return dpi
    except Exception:
        logger.exception("Enhanced dimensions rejected")
        raise


def workflow(image, model, prefix):
    try:
        if not all(isinstance(s,str) and s for s in (image,model,prefix)):
            raise ValueError("Explicit image, model and output required")
        return {"1":{"class_type":"LoadImage","inputs":{"image":image}},
                "2":{"class_type":"UpscaleModelLoader","inputs":{"model_name":model}},
                "3":{"class_type":"ImageUpscaleWithModel","inputs":{"upscale_model":["2",0],
                                                                   "image":["1",0]}},
                "7":{"class_type":"SaveImage","inputs":{"images":["3",0],
                                                       "filename_prefix":prefix}}}
    except Exception:
        logger.exception("Enhancement graph refused")
        raise
