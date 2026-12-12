"""Validated shot plan and reproducible SDXL API graph (no network)."""
import json
import logging
from pathlib import Path
import re

if __package__:
    from .video_project_direction import direction
else:
    from video_project_direction import direction

logger = logging.getLogger(__name__)
WIDTH, HEIGHT = 1344, 768
NEGATIVE = ("blurry, low resolution, deformed hands, extra fingers, duplicated limbs, "
            "inconsistent anatomy, text, watermark, logo, oversaturated, flat vector art")


def load_plan(path):
    try:
        with Path(path).open("rb") as src:
            raw = src.read(65537)
        if len(raw) > 65536:
            raise ValueError("Shot plan exceeds size limit")
        plan = json.loads(raw)
        if plan["schema"] not in ("penny.opening-shot-plan/v1", "penny.video-shot-plan/v2"):
            raise ValueError("Incorrect shot schema")
        shots = plan["shots"]
        if not isinstance(shots, list) or not 1 <= len(shots) <= 24:
            raise ValueError("Invalid shot count")
        ids = set()
        for shot in shots:
            key = shot["id"]
            if not re.fullmatch(r"[0-9]{2}-[a-z0-9-]{1,40}", key) or key in ids:
                raise ValueError("Invalid or duplicate shot identity")
            ids.add(key)
            if type(shot["scene"]) is not int or shot["scene"] < 1:
                raise ValueError("Invalid scene number")
            if any(not isinstance(shot[k], str) or not 1 <= len(shot[k].strip()) <= 2000
                   for k in ("beat", "prompt", "motion")):
                raise ValueError("Missing shot detail")
        for value in (plan["style"], plan["character"]["description"]):
            if not isinstance(value, str) or not 1 <= len(value.strip()) <= 2000:
                raise ValueError("Missing visual direction")
        return direction(plan, path, raw)
    except Exception:
        logger.exception("Shot plan rejected")
        raise


def workflow(plan, shot, checkpoint, seed, prefix):
    try:
        if not checkpoint or type(seed) is not int or not 0 <= seed < 2**64:
            raise ValueError("Invalid SDXL configuration")
        positive = plan["style"] + ". " + shot["prompt"]
        if shot["character_visible"]:
            positive += ". " + plan["character"]["description"]
        def node(kind, **inputs):
            return {"class_type": kind, "inputs": inputs}
        return {
            "1": node("CheckpointLoaderSimple", ckpt_name=checkpoint),
            "2": node("CLIPTextEncode", text=positive, clip=["1", 1]),
            "3": node("CLIPTextEncode", text=NEGATIVE, clip=["1", 1]),
            "4": node("EmptyLatentImage", width=WIDTH, height=HEIGHT, batch_size=1),
            "5": node("KSampler", model=["1", 0], positive=["2", 0],
                      negative=["3", 0], latent_image=["4", 0], seed=seed,
                      steps=40, cfg=6.5, sampler_name="dpmpp_2m",
                      scheduler="karras", denoise=1.0),
            "6": node("VAEDecode", samples=["5", 0], vae=["1", 2]),
            "7": node("SaveImage", images=["6", 0], filename_prefix=prefix),
        }
    except Exception:
        logger.exception("SDXL graph construction failed")
        raise
