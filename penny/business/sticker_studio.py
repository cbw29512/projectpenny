"""Versioned private design studio; old sticker-svg-v1 artifacts are untouched."""
import json
import logging
from dataclasses import dataclass
from html import escape

from .draft_parse import _unique
from .store import _text
from .sticker_studio_styles import PALETTES, SHAPES, MOTIFS, FONTS

logger = logging.getLogger(__name__)
SCHEMA = "penny-sticker-studio-v2"


@dataclass(frozen=True, slots=True)
class Design:
    lines: tuple[str, ...]
    palette: str
    shape: str
    motif: str
    font: str


@dataclass(frozen=True, slots=True)
class Collection:
    title: str
    designs: tuple[Design, ...]


def parse_collection(raw):
    """Exact JSON shape and finite choices; no arbitrary drawing instructions."""
    try:
        if type(raw) is not str or not 1 <= len(raw) <= 4000:
            return None
        data = json.loads(raw, object_pairs_hook=_unique)
        if (type(data) is not dict or set(data) != {"schema", "title", "stickers"}
                or data["schema"] != SCHEMA or not _text(data["title"], 100)
                or not data["title"].isascii()):
            return None
        stickers = data["stickers"]
        if type(stickers) is not list or not 1 <= len(stickers) <= 6:
            return None
        designs = []
        seen = set()
        for s in stickers:
            if type(s) is not dict or set(s) != {"lines", "palette", "shape", "motif", "font"}:
                return None
            lines = s["lines"]
            if (type(lines) is not list or not 1 <= len(lines) <= 3
                    or not all(_text(line, 22) and all(32 <= ord(c) <= 126 for c in line)
                               for line in lines)):
                return None
            key = tuple(" ".join(line.split()).casefold() for line in lines)
            if key in seen or len(set(key)) != len(key):
                return None
            seen.add(key)
            for field, choices in (("palette", PALETTES), ("shape", SHAPES),
                                   ("motif", MOTIFS), ("font", FONTS)):
                if type(s[field]) is not str or s[field] not in choices:
                    return None
            designs.append(Design(tuple(lines), s["palette"], s["shape"], s["motif"], s["font"]))
        return Collection(data["title"], tuple(designs))
    except (ValueError, TypeError, RecursionError) as exc:
        logger.info("Studio specification refused (%s)", type(exc).__name__)
        return None


def draw(design):
    """Every SVG element is trusted code; only escaped text comes from Penny."""
    bg, fg, accent = PALETTES[design.palette]
    family, weight = FONTS[design.font]
    parts = [SHAPES[design.shape] + f' fill="{bg}" stroke="#FFFFFF" stroke-width="12"/>',
             f'<g transform="translate(157 60) scale(.86)" fill="none" stroke="{accent}" stroke-width="6" stroke-linecap="round" stroke-linejoin="round">{MOTIFS[design.motif]}</g>',
             f'<path d="M139 153H261" stroke="{accent}" stroke-width="3" stroke-linecap="round"/>']
    for j, line in enumerate(design.lines):
        y = 222 + (j - (len(design.lines)-1)/2)*35
        width = min(254, max(16, len(line)*17))
        parts.append(f'<text x="200" y="{y:g}" text-anchor="middle" font-family="{family}" font-weight="{weight}" font-size="29" fill="{fg}" textLength="{width}" lengthAdjust="spacingAndGlyphs">{escape(line)}</text>')
    parts.append(f'<text x="200" y="301" text-anchor="middle" font-family="sans-serif" font-weight="700" font-size="16" letter-spacing="3" fill="{accent}">PENNY</text>')
    return "\n".join(parts)


def render_collection(raw):
    """Return sheet and individual SVGs from the same validated specification."""
    try:
        collection = parse_collection(raw)
        if collection is None:
            return None
        start = '<svg xmlns="http://www.w3.org/2000/svg"'
        title = "<title>" + escape(collection.title) + "</title>"
        sheet = [start + ' width="840" height="1260" viewBox="0 0 840 1260">', title]
        singles = []
        for i, design in enumerate(collection.designs):
            art = draw(design)
            single = [start + ' width="2048" height="2048" viewBox="0 0 400 400">',
                      title, art, "</svg>"]
            singles.append("\n".join(single))
            sheet.append(f'<g transform="translate({10+(i%2)*420} {10+(i//2)*420})">')
            sheet.extend((art, "</g>"))
        sheet.append("</svg>")
        return {"schema": SCHEMA, "sheet": "\n".join(sheet), "stickers": tuple(singles),
                "commercial_release_authorized": False}
    except (ValueError, TypeError, KeyError) as exc:
        logger.error("Studio render refused (%s)", type(exc).__name__)
        return None
