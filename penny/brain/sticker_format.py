"""Versioned output-format contract for the exact schema recovery prompt.

This only controls response formatting, not authority, task routing or data access.
Neither prompt text nor a model can supply an arbitrary schema.
"""
import json
import logging
import re
from uuid import UUID

logger = logging.getLogger(__name__)

# Shared wire vocabulary: keep transport, diagnosis and mentor admission aligned.
SCHEMA_ERRORS = frozenset(("lines_must_be_array","one_phrase_required",
    "phrase_must_be_string","phrase_length","phrase_characters",
    "invalid_sticker_count","invalid_sticker_object","invalid_palette",
    "invalid_object","invalid_json","invalid_title","invalid_response_size"))
DIAGNOSTIC_CODES = SCHEMA_ERRORS | {"quality_or_originality"}


def valid_schema_errors(value):
    return (type(value) is list and 1<=len(value)<=len(DIAGNOSTIC_CODES)
            and all(type(e) is str and e in DIAGNOSTIC_CODES for e in value)
            and value==sorted(set(value)) and bool(SCHEMA_ERRORS.intersection(value)))


def _unique(pairs):
    data = {}
    for key,value in pairs:
        if key in data:
            raise ValueError("duplicate recovery field")
        data[key] = value
    return data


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
        data = json.loads(request[len(PROMPT):],object_pairs_hook=_unique)
        if type(data) is not dict or set(data)!={"parent","sha256","failed_task","failed_sha256","errors"}:
            return None
        if any(type(data[k]) is not str or UUID(data[k]).int==0 or str(UUID(data[k]))!=data[k]
               for k in ("parent","failed_task")):
            return None
        if any(type(data[k]) is not str or not re.fullmatch(r"[a-f0-9]{64}",data[k])
               for k in ("sha256","failed_sha256")):
            return None
        if data["parent"]==data["failed_task"] or not valid_schema_errors(data["errors"]):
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
