"""Reusable vector sets for the original fictional long-form pilot."""
from PIL import Image, ImageDraw, ImageFont
from functools import lru_cache

W, H = 960, 540
INK = "#18283c"
TEAL = "#49c5aa"
GOLD = "#f7be64"
PAPER = "#f1e5cc"


@lru_cache(maxsize=32)
def font(size):
    return ImageFont.load_default(size=size)


def label(draw, xy, text, size=22, fill=INK, anchor="la"):
    draw.text(xy, text, font=font(size), fill=fill, anchor=anchor)


def rect(draw, box, fill, radius=8, outline=None):
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=2)


def room(draw, color):
    draw.rectangle((0, 0, W, 363), fill=color)
    draw.rectangle((0, 363, W, H), fill="#c3aa8e")
    for x in range(-400, W + 400, 120):
        draw.line((480, 363, x, H), fill="#ae9279", width=2)
    draw.line((0, 363, W, 363), fill=INK, width=3)


def window(draw, x, y, w=180, h=130):
    rect(draw, (x, y, x+w, y+h), "#a6d8de", 4, INK)
    draw.line((x+w//2, y, x+w//2, y+h), fill=INK, width=3)
    draw.line((x, y+h//2, x+w, y+h//2), fill=INK, width=3)


def desk(draw, x, y, w=250):
    rect(draw, (x, y, x+w, y+16), "#925a48", 4)
    draw.rectangle((x+18, y+16, x+30, y+88), fill=INK)
    draw.rectangle((x+w-30, y+16, x+w-18, y+88), fill=INK)


def background(location, night=False):
    """Each set has its own recognizable geometry, props and color palette."""
    img = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(img)
    if location == "street":
        d.rectangle((0, 0, W, 290), fill="#253c60" if night else "#9bcad5")
        for i, x in enumerate(range(-30, W, 122)):
            y = 105 + (i*43) % 120
            d.rectangle((x, y, x+108, 335), fill=("#667c94","#b28478","#d1b58f")[i%3])
            for xx in range(x+12, x+95, 28):
                for yy in range(y+15, 310, 35):
                    d.rectangle((xx, yy, xx+16, yy+20), fill="#f9d88e" if night else "#e1eff0")
        d.rectangle((0, 335, W, H), fill="#7f8b93")
        d.rectangle((0, 345, W, 370), fill="#d8cdbb")
        for x in range(0, W, 100):
            d.rectangle((x, 454, x+48, 459), fill="#f5e7ba")
    elif location == "home":
        room(d, "#dfd7c8" if not night else "#8d9cae")
        window(d, 72, 90)
        rect(d, (40, 300, 315, 398), "#607d92", 15)
        rect(d, (58, 281, 293, 333), "#719ab0", 15)
        desk(d, 650, 320, 245)
        rect(d, (730, 116, 883, 238), "#e5bf91", 6, INK)
        label(d, (806, 177), "HOME", 24, anchor="mm")
    elif location == "cafe":
        room(d, "#e8bd89")
        rect(d, (45, 92, 300, 220), "#344f49")
        label(d, (172, 118), "COFFEE", 30, "#ffffff", "ma")
        for y in (162, 188):
            d.line((75, y, 262, y), fill="#c6d8c7", width=3)
        window(d, 650, 95, 240, 145)
        desk(d, 75, 334, 280)
        desk(d, 660, 332, 220)
        for x in (100, 145, 190):
            rect(d, (x, 308, x+28, 333), "#f8efdc", 3, INK)
    elif location == "office":
        room(d, "#c9d7dc")
        window(d, 55, 92, 260, 150)
        rect(d, (660, 85, 902, 242), "#f4f5ef", 6, INK)
        for i, height in enumerate((25, 60, 44, 92)):
            d.rectangle((690+i*44, 210-height, 716+i*44, 210), fill=TEAL)
        desk(d, 40, 330, 245)
        desk(d, 680, 330, 225)
        for x in (85, 710):
            rect(d, (x, 271, x+120, 325), INK)
            rect(d, (x+8, 279, x+112, 315), "#a7cddd")
    elif location == "shop":
        room(d, "#e8e6d7")
        for x in (40, 670):
            rect(d, (x, 90, x+240, 320), "#b5c9cf")
            for y in (155, 226, 298):
                d.line((x+5, y, x+235, y), fill=INK, width=4)
                for i in range(4):
                    rect(d, (x+18+i*56, y-44, x+49+i*56, y-5), "#526a83", 4)
        desk(d, 690, 340, 220)
    elif location == "court":
        room(d, "#d6c2a5")
        for x in (55, 855):
            d.rectangle((x, 65, x+40, 365), fill="#f0e1c7")
        rect(d, (365, 115, 595, 238), "#8f624e", 4)
        label(d, (480, 176), "COURT", 28, "#ffffff", "mm")
        desk(d, 55, 340, 255)
        desk(d, 650, 340, 255)
    elif location == "news":
        room(d, "#91abbf")
        rect(d, (280, 75, 680, 245), "#293f5a")
        label(d, (480, 160), "LIVE NEWS", 42, "#ffffff", "mm")
        desk(d, 340, 340, 280)
        for x in (110, 790):
            rect(d, (x, 150, x+65, 192), INK, 6)
            d.line((x+30, 190, x+30, 350), fill=INK, width=7)
    else:
        raise ValueError("Unsupported set")
    return img
