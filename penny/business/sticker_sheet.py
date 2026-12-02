"""Restricted typography sticker renderer: model supplies text, not SVG code."""
import json
import logging
from html import escape
from .draft_parse import _unique
from .store import _text

logger = logging.getLogger(__name__)
PALETTES = {
    "copper": ("#713F26", "#FFF3D6"),
    "plum": ("#572D64", "#FFF1FF"),
    "ink": ("#202D40", "#FFFFFF"),
}


def render_sticker_sheet(raw):
    """Return deterministic private SVG, with no external resources or scripts."""
    try:
        if type(raw) is not str or not 1 <= len(raw) <= 4000:
            return None
        data = json.loads(raw, object_pairs_hook=_unique)
        if type(data) is not dict or set(data) != {"title", "stickers"}:
            return None
        if not _text(data["title"], 100):
            return None
        stickers = data["stickers"]
        if type(stickers) is not list or not 1 <= len(stickers) <= 6:
            return None
        parts = ['<svg xmlns="http://www.w3.org/2000/svg" width="900" height="1200" viewBox="0 0 900 1200">',
                 '<title>' + escape(data["title"]) + '</title>']
        seen = set()
        for i, sticker in enumerate(stickers):
            if type(sticker) is not dict or set(sticker) != {"lines", "palette"}:
                return None
            lines, palette = sticker["lines"], sticker["palette"]
            if (type(palette) is not str or palette not in PALETTES
                    or type(lines) is not list or not 1 <= len(lines) <= 3
                    or not all(_text(line, 24) and line.isascii() for line in lines)):
                return None
            key = tuple(line.strip().casefold() for line in lines)
            if key in seen:
                return None
            seen.add(key)
            bg, fg = PALETTES[palette]
            x, y = 30 + (i % 2)*450, 30 + (i//2)*400
            parts.append(f'<g transform="translate({x} {y})">')
            parts.append(f'<rect x="3" y="3" width="384" height="334" rx="45" fill="{bg}" stroke="{fg}" stroke-width="6"/>')
            for j, line in enumerate(lines):
                line_y = 140 - 18*(len(lines)-1) + j*36
                # Fixed textLength prevents long permitted lines clipping.
                parts.append(f'<text x="195" y="{line_y}" text-anchor="middle" font-family="sans-serif" font-size="27" fill="{fg}" textLength="{min(320, max(20, len(line)*15))}" lengthAdjust="spacingAndGlyphs">{escape(line)}</text>')
            parts.append(f'<text x="195" y="285" text-anchor="middle" font-family="sans-serif" font-size="20" fill="{fg}">PENNY</text></g>')
        parts.append('</svg>')
        return "\n".join(parts)
    except (ValueError, TypeError, RecursionError) as exc:
        logger.info("Sticker specification rejected (%s)", type(exc).__name__)
        return None
