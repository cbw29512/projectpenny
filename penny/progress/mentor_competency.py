"""Versioned competency fixture for the supported sticker recovery procedure."""
import json
import logging
from hashlib import sha256

from penny.business.mentor_wire import canonical
from penny.business.sticker_schema_recovery import recovery_candidate

logger=logging.getLogger(__name__)
VERSION="penny-sticker-competency-v1"
# Separate practice and retention topics; the mentor receives no case material.
PRACTICE=("gardening","woodworking","baking")
HOLDOUT=("astronomy","cycling","origami")
PHASES=("baseline","assisted","retention")
PRIOR=json.dumps({"title":"Original reference","stickers":[
    {"lines":[s],"palette":"ink"} for s in ("Tiny wins","Small steps",
    "Stay curious","Make things","Keep learning","Try again")]})
LESSON="Before returning, count all six sticker objects, verify each lines value is an array of exactly one string, check length and allowed characters, and remove duplicate phrases."


def cases(phase):
    if phase=="baseline":
        return PRACTICE+HOLDOUT
    if phase=="assisted":
        return PRACTICE
    if phase=="retention":
        return HOLDOUT
    raise ValueError("unknown benchmark phase")


def prompt(case,phase):
    """Same task wording; only the fixed reviewed lesson is added in treatment."""
    if case not in cases(phase):
        raise ValueError("unknown case")
    base=("Create six original printable stickers about "+case+". "
        "Return JSON only with title and stickers. Each sticker has lines "
        "and palette (ink, copper or plum). Each lines field must be an array of "
        "one distinct phrase of 1 to 18 letters and spaces only. Title 1 to 100 "
        "characters. No brands, copied slogans or profanity. Prior design to avoid: "+PRIOR)
    return base if phase=="baseline" else base+" Reviewed procedure: "+LESSON


def suite_digest():
    return sha256(canonical({"version":VERSION,"prior":PRIOR,"cases":{
        phase:{case:prompt(case,phase) for case in cases(phase)}
        for phase in PHASES}})).hexdigest()


def score(phase,records):
    """Evaluate bounded raw outputs, not model-provided correctness claims."""
    try:
        expected=cases(phase)
        if type(records) is not dict or set(records)!=set(expected):
            raise ValueError("incomplete benchmark")
        results={}
        for case in expected:
            row=records[case]
            if type(row) is not dict or set(row)!={"output","elapsed_ms","status"}:
                raise ValueError("invalid benchmark observation")
            elapsed=row["elapsed_ms"]
            status=row["status"]
            raw=row["output"]
            if type(elapsed) is not int or not 0<=elapsed<=900000:
                raise ValueError("invalid benchmark duration")
            if status=="returned" and elapsed>=1 and type(raw) is str and len(raw)<=16000:
                digest=sha256(raw.encode("utf-8")).hexdigest()
                passed=recovery_candidate(raw,PRIOR)
            elif status in ("timeout","execution_error") and elapsed>=1 and raw is None:
                digest=None
                passed=False
            elif status=="not_run" and elapsed==0 and raw is None:
                digest=None
                passed=False
            else:
                raise ValueError("invalid benchmark output")
            results[case]={"passed":passed,"status":status,"elapsed_ms":elapsed,
                           "output_sha256":digest}
        return results
    except Exception as exc:
        logger.error("Competency evidence refused (%s)",type(exc).__name__)
        raise


def compare(baseline,assisted,retention):
    """Matched topic blocks; no proof of general intelligence or causality."""
    def block(before,after,topics):
        return {"attempted":len(topics),
            "baseline_correct":sum(before[t]["passed"] for t in topics),
            "treatment_correct":sum(after[t]["passed"] for t in topics),
            "baseline_failures":sum(before[t]["status"]!="returned" for t in topics),
            "treatment_failures":sum(after[t]["status"]!="returned" for t in topics),
            "baseline_ms":sum(before[t]["elapsed_ms"] for t in topics),
            "treatment_ms":sum(after[t]["elapsed_ms"] for t in topics)}
    try:
        return {"practice":block(baseline,assisted,PRACTICE),
                "retention":block(baseline,retention,HOLDOUT),
                "causality_verified":False,"memory_approved":False,
                "general_intelligence_verified":False}
    except Exception as exc:
        logger.error("Competency comparison unavailable (%s)",type(exc).__name__)
        raise
