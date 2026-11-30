"""Pure mentor routing contract; no networking, tool execution or state writes."""
import json
import logging
import re
from hashlib import sha256
from uuid import UUID

logger = logging.getLogger(__name__)
VERSION = "penny-mentor-v1"
OBJECTIVE = "propose_testable_schema_recovery_procedure"
CODES = frozenset(("invalid_response_size","invalid_object","invalid_title",
    "invalid_sticker_count","invalid_sticker_object","invalid_palette",
    "lines_must_be_array","one_phrase_required","phrase_must_be_string",
    "phrase_length","phrase_characters","quality_or_originality","invalid_json"))
UUID_FIELDS = ("parent_task_id","experiment_id","failed_task_id")
HASH_FIELDS = ("parent_sha256","failed_result_sha256")
LESSON_FIELDS = frozenset(("format",*UUID_FIELDS,*HASH_FIELDS,
    "observed_failure_codes","proposed_strategy","recovery","memory_approved",
    "commercial_release_authorized"))
REQUEST_FIELDS = frozenset(("version","objective",*UUID_FIELDS,*HASH_FIELDS,
    "observed_failure_codes"))


def _uuid(value):
    return type(value) is str and UUID(value).int!=0 and str(UUID(value))==value


def _hash(value):
    return type(value) is str and re.fullmatch(r"[a-f0-9]{64}",value) is not None


def _codes(value):
    return (type(value) is list and 1<=len(value)<=len(CODES)
        and all(type(v) is str and v in CODES for v in value)
        and value==sorted(set(value)))


def _digest(data):
    return sha256(json.dumps(data,sort_keys=True,ensure_ascii=True,
        separators=(",",":")).encode()).hexdigest()


def _request_valid(data):
    return (type(data) is dict and set(data)==REQUEST_FIELDS
        and data["version"]==VERSION and data["objective"]==OBJECTIVE
        and all(_uuid(data[k]) for k in UUID_FIELDS)
        and len(set(data[k] for k in UUID_FIELDS))==len(UUID_FIELDS)
        and all(_hash(data[k]) for k in HASH_FIELDS)
        and _codes(data["observed_failure_codes"]))


def route(lesson, *, available):
    """Return deterministic advice-only assignment proposal or an idle reason."""
    try:
        if type(available) is not bool or type(lesson) is not dict or set(lesson)!=LESSON_FIELDS:
            raise ValueError("invalid lesson")
        if (lesson["format"]!="penny-sticker-lesson-v1"
                or lesson["proposed_strategy"]!="fixed_single_phrase_json_schema"
                or lesson["memory_approved"] is not False
                or lesson["commercial_release_authorized"] is not False):
            raise ValueError("invalid lesson authority")
        data = {"version":VERSION,"objective":OBJECTIVE,
            **{k:lesson[k] for k in (*UUID_FIELDS,*HASH_FIELDS)},
            "observed_failure_codes":lesson["observed_failure_codes"]}
        if not _request_valid(data):
            raise ValueError("invalid evidence")
        followup = lesson["recovery"]
        if type(followup) is not dict or set(followup)!={"status","task_id",
                "result_sha256","artifact_sha256"}:
            raise ValueError("invalid recovery state")
        # Only an unrequested recovery can be escalated at this stage. Existing
        # local queued, failed or completed work needs separate routing policy.
        if followup["status"]!="not_requested":
            if followup["status"] not in ("queued","running","failed","expired",
                    "canceled","validation_failed","validation_passed",
                    "private_artwork_staged","evidence_unavailable"):
                raise ValueError("unknown recovery state")
            return {"status":"local_recovery_exists","assignment":None}
        if any(followup[k] is not None for k in ("task_id","result_sha256","artifact_sha256")):
            raise ValueError("invalid empty recovery state")
        if not available:
            return {"status":"mentor_unavailable","assignment":None}
        data["observed_failure_codes"]=list(data["observed_failure_codes"])
        return {"status":"mentor_proposed","assignment":dict(data,assignment_id=_digest(data))}
    except (ValueError,TypeError,KeyError,RecursionError) as exc:
        logger.warning("Mentor proposal refused (%s)",type(exc).__name__)
        return {"status":"invalid_evidence","assignment":None}


def valid_assignment(assignment):
    try:
        if type(assignment) is not dict or set(assignment)!=REQUEST_FIELDS|{"assignment_id"}:
            return False
        data={k:v for k,v in assignment.items() if k!="assignment_id"}
        return _request_valid(data) and assignment["assignment_id"]==_digest(data)
    except (ValueError,TypeError,KeyError,RecursionError):
        return False


def quarantine(assignment,response):
    """Validate response envelope, never claim its semantic truth or approval."""
    try:
        if not valid_assignment(assignment) or type(response) is not dict:
            return None
        if set(response)!={"assignment_id","procedure","test_proposal"}:
            return None
        if response["assignment_id"]!=assignment["assignment_id"]:
            return None
        for key in ("procedure","test_proposal"):
            text=response[key]
            if (type(text) is not str or not 1<=len(text)<=1000
                    or not text.strip() or not text.isascii()
                    or any(ord(c)<32 or ord(c)>126 for c in text)):
                return None
        return {"status":"quarantined_advice",**response,
                "memory_approved":False,"commercial_release_authorized":False}
    except (ValueError,TypeError,KeyError,RecursionError) as exc:
        logger.warning("Mentor response refused (%s)",type(exc).__name__)
        return None
