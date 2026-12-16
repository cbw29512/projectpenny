"""Articulated keyframe experiment for the existing synthetic garden robot.

Pose data is separate from the master geometry. No image model is invoked.
The prototype is not an approved illustration or a general character system.
"""
import logging
from math import hypot

from scripts.print_reference_fixture import SIZE, fixture_image

logger = logging.getLogger(__name__)
POSES = {
    "rest": None,
    "plant": {"shoulder": (602,525), "elbow": (704,609), "hand": (762,765)}
}
# Master canvas coordinates; the hand approaches the top of a raised bed.
SEED = (762,817)
BED = (670,815,871,1015)


def limb(draw, a, b, width):
    """Rounded rigid link, outlined independently of its joint rotation."""
    try:
        dx,dy = b[0]-a[0],b[1]-a[1]
        length = hypot(dx,dy)
        if length <= 0:
            raise ValueError("Degenerate arm link")
        r = width/2
        nx,ny = -dy*r/length,dx*r/length
        points = [(round(x+sign*nx),round(y+sign*ny))
                  for (x,y),sign in ((a,1),(b,1),(b,-1),(a,-1))]
        draw.polygon(points,fill="white",outline="black",width=8)
    except Exception:
        logger.exception("Invalid rigid arm link")
        raise


def character(pose):
    try:
        joints = POSES[pose]
        def arm(draw):
            a,b,c = (joints[k] for k in ("shoulder","elbow","hand"))
            limb(draw,a,b,72)
            limb(draw,b,c,72)
            x,y = b
            draw.ellipse((x-36,y-36,x+36,y+36),fill="white",outline="black",width=8)
            x,y = c
            # Same 92 x 80 round hand as the canonical fixture.
            draw.ellipse((x-46,y-40,x+46,y+40),fill="white",outline="black",width=8)
        return fixture_image(round_arm=arm if joints else None,background=(0,0,0,0))
    except Exception:
        logger.exception("Character pose refused")
        raise


def background():
    """Separate restrained line-art scenery; never redraw the robot."""
    try:
        from PIL import Image, ImageDraw
        image = Image.new("RGBA",SIZE,"white")
        d = ImageDraw.Draw(image)
        d.arc((-240,320,550,710),195,350,fill="black",width=5)
        d.arc((490,350,1120,780),190,330,fill="black",width=5)
        for x in range(20,870,74):
            d.polygon([(x,665),(x+22,631),(x+44,665),(x+44,773),(x,773)],
                      fill="white",outline="black",width=5)
        d.line((0,691,895,691),fill="black",width=5)
        d.line((0,744,895,744),fill="black",width=5)
        d.arc((-300,940,1196,1240),180,360,fill="black",width=5)
        # Small plants, kept near the side of the canvas.
        for x,y in ((100,930),(833,544)):
            d.line((x,y,x,y+64),fill="black",width=5)
            d.ellipse((x-33,y+4,x,y+28),fill="white",outline="black",width=5)
            d.ellipse((x,y-10,x+31,y+14),fill="white",outline="black",width=5)
        return image
    except Exception:
        logger.exception("Garden background failed")
        raise


def foreground():
    try:
        from PIL import Image, ImageDraw
        image = Image.new("RGBA",SIZE,(0,0,0,0))
        d = ImageDraw.Draw(image)
        x1,y1,x2,y2 = BED
        d.rounded_rectangle((x1,y1+25,x2,y2),radius=24,fill="white",outline="black",width=7)
        d.ellipse((x1,y1,x2,y1+65),fill="white",outline="black",width=7)
        d.arc((714,831,810,869),0,180,fill="black",width=5)
        x,y = SEED
        d.ellipse((x-24,y-27,x+24,y+27),fill="white",outline="black",width=6)
        d.arc((x-18,y-19,x+18,y+19),270,90,fill="black",width=4)
        d.line((x1+22,y2-32,x2-22,y2-32),fill="black",width=5)
        return image
    except Exception:
        logger.exception("Garden foreground failed")
        raise


def composite(back, actor, front):
    try:
        from PIL import Image
        if any(layer.mode!="RGBA" or layer.size!=SIZE for layer in (back,actor,front)):
            raise ValueError("Incompatible scene layer")
        return Image.alpha_composite(Image.alpha_composite(back,actor),front).convert("RGB")
    except Exception:
        logger.exception("Garden scene compositing failed")
        raise
