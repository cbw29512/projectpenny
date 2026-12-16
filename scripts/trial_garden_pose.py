"""Export one owner-reviewable articulated planting keyframe and editable layers."""
import argparse
from hashlib import sha256
import json
import logging
import os
from pathlib import Path
from time import monotonic

from scripts.garden_pose import POSES, SEED, BED, character, background, foreground, composite
from scripts.print_reference_fixture import fixture_image, SIZE
from scripts.compare_print_reference import digest

logger = logging.getLogger(__name__)


def save(image,path,format="PNG",**kwargs):
    with path.open("xb") as stream:
        image.save(stream,format=format,**kwargs)


def build(anchor,output):
    try:
        from PIL import Image, ImageDraw, ImageFont, ImageChops
        anchor,root = Path(anchor),Path(output)
        anchor_hash = digest(anchor)
        with Image.open(anchor) as source:
            if source.format!="PNG" or source.size!=SIZE:
                raise ValueError("Require original fixture PNG")
            original = source.convert("RGB")
        # Compare decoded pixels, not PNG compression between Pillow versions.
        if ImageChops.difference(original,fixture_image().convert("RGB")).getbbox():
            raise ValueError("Retained reference differs from canonical master")
        if not root.is_absolute() or root.parent.resolve(strict=True)!=root.parent:
            raise ValueError("Require canonical private output parent")
        started = monotonic()
        root.mkdir(mode=0o700,exist_ok=False)
        back,front = background(),foreground()
        rest,actor = character("rest"),character("plant")
        rows = {"background.png":back,"foreground.png":front,
                "character-rest.png":rest,"character-plant.png":actor,
                "candidate.png":composite(back,actor,front)}
        for name,image in rows.items():
            save(image,root/name)
        sheet = Image.new("RGB",(1500,680),"white")
        draw = ImageDraw.Draw(sheet)
        font = ImageFont.load_default(size=23)
        for index,(image,label) in enumerate(((original,"Master character"),
                (composite(back,rest,front),"Neutral pose"),
                (rows["candidate.png"],"Articulated planting pose"))):
            image = image.copy()
            image.thumbnail((470,610))
            x = index*500+15
            draw.text((x,12),label,font=font,fill="black")
            sheet.paste(image,(x+(470-image.width)//2,50))
        save(sheet,root/"preview.jpg","JPEG",quality=94)
        if digest(anchor)!=anchor_hash:
            raise ValueError("Master reference changed during export")
        manifest = {"schema":"penny.garden-pose-result/v1",
                    "anchor_sha256":anchor_hash,"canvas":list(SIZE),
                    "pose":POSES["plant"],"seed_center":SEED,"bed":BED,
                    "files":{name:digest(root/name) for name in (*rows,"preview.jpg")},
                    "elapsed_seconds":round(monotonic()-started,3),
                    "inference_used":False,"state":"awaiting_owner",
                    "owner_approved":False,"publication_authorized":False}
        with (root/"result.json").open("x",encoding="utf-8") as stream:
            json.dump(manifest,stream,indent=2)
        return manifest
    except Exception:
        logger.exception("Articulated keyframe export stopped; retain existing files")
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("anchor")
    parser.add_argument("output")
    args = parser.parse_args()
    os.umask(0o077)
    logging.basicConfig(level=logging.INFO)
    print(json.dumps(build(**vars(args)),indent=2))
