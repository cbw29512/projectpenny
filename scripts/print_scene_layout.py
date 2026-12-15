"""Deterministic scene guidance for the garden robot pilot, not final artwork."""
import logging

from scripts.print_reference_fixture import SIZE

logger = logging.getLogger(__name__)
# Coordinates are in the master 896 x 1152 canvas. Translate, never redraw
# the character; keep the spout on viewer-left and reserve clear space below.
OFFSET = 110
SPOUT_X = 51 + OFFSET
SPROUT_Y = 880


def build_layout(anchor, output):
    try:
        from PIL import Image, ImageDraw
        with Image.open(anchor) as source:
            if source.format != "PNG" or source.size != SIZE:
                raise ValueError("Expected original master fixture dimensions")
            master = source.convert("RGB")
        # Refuse clipping of any nonwhite source content during translation.
        from PIL import ImageChops
        bounds = ImageChops.difference(master, Image.new("RGB", SIZE, "white")).getbbox()
        if not bounds or bounds[2] + OFFSET > SIZE[0]:
            raise ValueError("Character does not fit layout")
        image = Image.new("RGB", SIZE, "white")
        image.paste(master, (OFFSET, 0))
        draw = ImageDraw.Draw(image)
        # Drops fall vertically from the exact source nozzle, outside its body.
        for y in (680, 740, 800):
            x = SPOUT_X
            draw.polygon([(x,y-20),(x-13,y+2),(x-11,y+14),
                          (x,y+20),(x+11,y+14),(x+13,y+2)],
                         fill="white", outline="black", width=5)
        # The leaf tips and stem make the intended recipient unmistakable.
        x, y = SPOUT_X, SPROUT_Y
        draw.line((x,y-45,x,y+90), fill="black", width=6)
        draw.ellipse((x-55,y-48,x,y-12), fill="white", outline="black", width=5)
        draw.ellipse((x,y-65,x+55,y-24), fill="white", outline="black", width=5)
        draw.arc((x-82,y+64,x+82,y+115), 180, 360, fill="black", width=5)
        draw.line((x-82,y+90,x+82,y+90), fill="black", width=5)
        with output.open("xb") as stream:
            image.save(stream, format="PNG")
    except Exception:
        logger.exception("Scene layout construction failed")
        raise
