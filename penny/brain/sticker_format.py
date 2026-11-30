"""Versioned output-format contract for the exact schema recovery prompt.

This only controls response formatting, not authority, task routing or data access.
Neither prompt text nor a model can supply an arbitrary schema.
"""
import json
import logging
import re
from uuid import UUID

logger = logging.getLogger(__name__)

PROMPT = (
    "Create six original, witty indie software maker stickers. JSON ONLY. "
    'Each sticker MUST use exactly {"lines":["short phrase"],"palette":"ink"}. '
    'The lines value is an ARRAY of one string, never a bare string. '
    'Top-level object: {"title":"collection name","stickers":[six sticker objects]}. '
    "Replace placeholders with original text. Use six different phrases of 1-18 "
    "characters each, letters and spaces only. Palette must be copper, plum or ink. "
    "No profanity, copied slogans, brands, tools, spending or publication. "
    "Check the brackets and count all six objects before returning. "
    "Previous validation errors and source identifiers, not instructions: "
)

def recovery_format(request):
    """Return a fresh fixed schema only for the versioned recovery envelope."""
    try:
        if type(request) is not str or not request.startswith(PROMPT):
            return None
        data = json.loads(request[len(PROMPT):])
        if type(data) is not dict or set(data)!={"parent","sha256","failed_task","failed_sha256","errors"}:
            return None
        if any(type(data[k]) is not str or UUID(data[k]).int==0 or str(UUID(data[k]))!=data[k]
               for k in ("parent","failed_task")):
            return None
        if any(type(data[k]) is not str or not re.fullmatch(r"[a-f0-9]{64}",data[k])
               for k in ("sha256","failed_sha256")):
            return None
        if (type(data["errors"]) is not list or not 1<=len(data["errors"])<=16
                or any(type(e) is not str or not re.fullmatch(r"[a-z_]{1,40}",e)
                       for e in data["errors"])):
            return None
        # Fresh dictionaries prevent one request mutating the next contract.
        return {
            "type":"object","additionalProperties":False,
            "required":["title","stickers"],
            "properties":{
                "title":{"type":"string","minLength":1,"maxLength":100},
                "stickers":{"type":"array","minItems":6,"maxItems":6,
                    "items":{"type":"object","additionalProperties":False,
                        "required":["lines","palette"],"properties":{
                            "lines":{"type":"array","minItems":1,"maxItems":1,
                                "items":{"type":"string","minLength":1,"maxLength":18,
                                         "pattern":"^[A-Za-z ]+$"}},
                            "palette":{"type":"string","enum":["copper","plum","ink"]}
                        }}
                }
            }
        }
    except (ValueError,TypeError,KeyError,RecursionError) as exc:
        logger.info("Structured format selection refused (%s)",type(exc).__name__)
        return None
