"""Original editorial pilot assets, derived from the observed calculator experiment."""
import json
import logging
from pathlib import Path
import sys
from PIL import Image, ImageDraw, ImageFont

logger = logging.getLogger(__name__)
LINES = [
    "I gave a local AI one job: build something worth selling.",
    "Its first product was a digital profit calculator.",
    "The math worked. The interface worked.",
    "But existing free calculators already did more.",
    "A working product is not the same as a good business idea.",
    "So we decided to keep the calculator for internal use.",
    "Next, Penny needs to test demand before building the next product.",
    "Can an AI learn to abandon a bad idea instead of wasting more time?",
    "That is the experiment. No promised profits, just real decisions."
]


def main():
    try:
        root = Path(sys.argv[1])
        root.mkdir(mode=0o700, exist_ok=False)
        (root / "script.json").write_text(json.dumps(LINES, indent=2), encoding="utf-8")
        img = Image.new("RGB", (1080, 1920), "#101a2b")
        draw = ImageDraw.Draw(img)
        def label(x, y, value, size, color):
            draw.text((x, y), value, font=ImageFont.load_default(size=size), fill=color)
        label(85, 190, "PROJECT PENNY", 56, "#a0b7ce")
        draw.rectangle((85, 290, 995, 299), fill="#42d4be")
        label(85, 420, "THE FIRST", 96, "#ffffff")
        label(85, 540, "PRODUCT", 96, "#ffffff")
        draw.rounded_rectangle((85, 820, 995, 1110), radius=26, fill="#23364d")
        label(135, 870, "PROFIT CALCULATOR", 48, "#ffffff")
        label(135, 975, "WORKS  /  NOT DIFFERENT", 40, "#42d4be")
        label(85, 1270, "A REAL BUSINESS", 52, "#ffffff")
        label(85, 1340, "EXPERIMENT", 52, "#ffffff")
        label(85, 1530, "EPISODE 01", 40, "#a0b7ce")
        img.save(root / "editorial.png")
        return 0
    except Exception:
        logger.exception("Editorial pilot preparation stopped")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
