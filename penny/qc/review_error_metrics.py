"""Shared QC error accounting from independently adjudicated diagnostic cases.

Counts are observations, not permissions or a new qualification gate.
No expected answers enter the model prompt.
"""
import logging

logger = logging.getLogger(__name__)
LABELS = {"pass":"pass","fail":"fail","blocked":"blocked",
          "satisfied":"pass","violated":"fail"}


def error_breakdown(rows):
    """Distinguish defect escapes, unsupported approvals and needless rework.

    Older aggregate-only records have no expected label. Report them as
    unclassified rather than treating them as correct or guessing a label.
    Categories are diagnostic cohorts, not claims about live products.
    """
    try:
        totals = {"classified":0,"unclassified":0,"false_accepts":0,
                  "missed_defects":0,"unsupported_accepts":0,
                  "false_rejections":0,"unnecessary_blocks":0,
                  "wrong_evidence":0,"invalid_responses":0}
        categories = {}
        for row in rows:
            expected = LABELS.get(row.get("expected"))
            actual = LABELS.get(row.get("status",row.get("verdict")))
            valid = row.get("valid") is True
            grounded = row.get("grounded") is True
            category = row.get("category","unspecified")
            bucket = categories.setdefault(category,{"total":0,"correct":0,"errors":0})
            bucket["total"] += 1
            bucket["correct"] += int(row.get("correct") is True)
            bucket["errors"] += int(row.get("correct") is not True)
            totals["invalid_responses"] += int(not valid)
            totals["wrong_evidence"] += int(valid and not grounded)
            if expected is None:
                totals["unclassified"] += 1
                continue
            totals["classified"] += 1
            if not valid:
                continue
            if actual == "pass":
                totals["false_accepts"] += int(expected != "pass" or not grounded)
                totals["missed_defects"] += int(expected == "fail")
                totals["unsupported_accepts"] += int(expected == "blocked" or not grounded)
            if expected == "pass":
                totals["false_rejections"] += int(actual == "fail")
                totals["unnecessary_blocks"] += int(actual == "blocked")
        return {**totals,"by_category":dict(sorted(categories.items()))}
    except Exception as exc:
        logger.warning("QC error accounting refused (%s)",type(exc).__name__)
        raise
