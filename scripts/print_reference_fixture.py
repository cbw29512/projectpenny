"""Deterministic synthetic character fixture for reference-conditioning trials.

Not a production illustration or an owner-approved character design.
"""
import logging

logger = logging.getLogger(__name__)
SIZE = (896, 1152)


def fixture_image(*, round_arm=None, background="white"):
    """Master geometry; optional pose callback changes only the round arm."""
    try:
        from PIL import Image, ImageDraw
        image = Image.new("RGBA", SIZE, background)
        d = ImageDraw.Draw(image)
        black, white, width = "black", "white", 8
        def box(bounds, radius=22):
            d.rounded_rectangle(bounds, radius=radius, fill=white, outline=black, width=width)
        def ellipse(bounds, fill=white):
            d.ellipse(bounds, fill=fill, outline=black, width=width)
        # Front view: character's right is viewer's left. Two antennas,
        # dome head, round body, integral watering can replacing right hand.
        for x in (350, 546):
            d.line((x, 245, x, 153), fill=black, width=width)
            ellipse((x-19, 115, x+19, 153))
        # Legs and arms behind the body.
        box((300, 710, 398, 914))
        box((498, 710, 596, 914))
        box((270, 891, 410, 967), 25)
        box((486, 891, 626, 967), 25)
        box((196, 485, 318, 568))
        if round_arm is None:
            box((578, 485, 700, 568))
            box((636, 532, 708, 691))
            ellipse((626, 665, 718, 745))
        else:
            round_arm(d)

        box((188, 531, 260, 651))
        # Integrated right-hand watering can, handle/spout, no separate hand.
        box((103, 632, 274, 767), 30)
        d.polygon([(110, 681), (59, 614), (40, 626), (103, 732)], fill=white)
        d.line([(110, 681), (59, 614), (40, 626), (103, 732)], fill=black, width=width)
        ellipse((34, 603, 68, 638))
        box((278, 462, 618, 754), 75)
        box((352, 540, 544, 665), 18)
        box((280, 220, 616, 461), 100)
        box((310, 280, 586, 418), 45)
        ellipse((349, 313, 397, 361), black)
        ellipse((499, 313, 547, 361), black)
        d.arc((405, 338, 491, 393), start=10, end=170, fill=black, width=width)
        return image
    except Exception:
        logger.exception("Reference fixture generation failed")
        raise


def draw_fixture(path):
    """Keep the original RGB reference encoding and default pose."""
    try:
        with open(path, "xb") as stream:
            fixture_image().convert("RGB").save(stream, format="PNG")
    except Exception:
        logger.exception("Reference fixture export failed")
        raise


def preview(root):
    """One compact comparison for human review, not an acceptance artifact."""
    try:
        from PIL import Image, ImageDraw, ImageFont
        sheet = Image.new("RGB", (1500, 680), "white")
        draw = ImageDraw.Draw(sheet)
        font = ImageFont.load_default(size=23)
        guide = ("layout.png", "Controlled scene guide") if (root/"layout.png").is_file() else ("composition.png", "Original SDXL scene")
        for index, (name, label) in enumerate((
                ("anchor.png", "Fixed test character"), guide,
                ("candidate.png", "FLUX reference edit"))):
            with Image.open(root / name) as source:
                image = source.convert("RGB")
            image.thumbnail((470, 610))
            x = index * 500 + 15
            draw.text((x, 12), label, font=font, fill="black")
            sheet.paste(image, (x + (470-image.width)//2, 50))
        with (root / "preview.jpg").open("xb") as stream:
            sheet.save(stream, format="JPEG", quality=94)
    except Exception:
        logger.exception("Reference comparison preview failed")
        raise
