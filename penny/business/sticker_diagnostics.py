"""Fixed diagnostic codes for a failed single-phrase sticker response."""
import json
import logging
import re

from .draft_parse import _unique
from .sticker_sheet import PALETTES
from .sticker_quality_retry import retry_candidate

logger = logging.getLogger(__name__)


def rejection_codes(raw, prior):
    """Do not echo untrusted model text into a subsequent prompt."""
    try:
        if retry_candidate(raw,prior):
            return ()
        if type(raw) is not str or not 1<=len(raw)<=4000:
            return ("invalid_response_size",)
        data = json.loads(raw,object_pairs_hook=_unique)
        if type(data) is not dict or set(data)!={"title","stickers"}:
            return ("invalid_object",)
        issues = set()
        title = data["title"]
        if type(title) is not str or not 1<=len(title)<=100:
            issues.add("invalid_title")
        stickers = data["stickers"]
        if type(stickers) is not list or len(stickers)!=6:
            return ("invalid_sticker_count",)
        for item in stickers:
            if type(item) is not dict or set(item)!={"lines","palette"}:
                issues.add("invalid_sticker_object")
                continue
            if type(item["palette"]) is not str or item["palette"] not in PALETTES:
                issues.add("invalid_palette")
            lines = item["lines"]
            if type(lines) is str:
                issues.add("lines_must_be_array")
                lines = [lines] # inspect only; never repair persisted bytes
            if type(lines) is not list or len(lines)!=1:
                issues.add("one_phrase_required")
                continue
            phrase = lines[0]
            if type(phrase) is not str:
                issues.add("phrase_must_be_string")
                continue
            if not 1<=len(phrase)<=24:
                issues.add("phrase_length")
            if not re.fullmatch(r"[A-Za-z0-9 ,.!?'-]+",phrase):
                issues.add("phrase_characters")
        return tuple(sorted(issues)) or ("quality_or_originality",)
    except (ValueError,TypeError,KeyError,RecursionError) as exc:
        logger.info("Sticker diagnostics rejected (%s)",type(exc).__name__)
        return ("invalid_json",)
