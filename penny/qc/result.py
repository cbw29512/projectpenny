"""Validation of authenticated, evidence-backed QC verdicts."""
import logging
from .common import (ValidationLimits, canonical_bytes, canonical_sha256, digest, exact_object,
                     integer, relative_path, text, uuid_text)
from .request import validate_review_request

logger = logging.getLogger(__name__)


def result_sha256(result):
    """Hash the canonical result without its self-referential digest field."""
    return canonical_sha256({key: value for key, value in result.items() if key != "result_sha256"})


def _validate(result, request, limits, now, authenticated_principal, expected_worker_id):
    exact_object(result, ("schema_version", "review_id", "task_id", "revision", "manifest_sha256",
        "reviewer", "verdict", "reviewed_at", "deterministic_checks", "criteria_results",
        "findings", "limitations", "result_sha256"), "review result")
    if type(result["schema_version"]) is not int or result["schema_version"] != 1:
        raise ValueError("Unsupported result schema")
    validate_review_request(request, limits=limits, now=now)
    task = request["task"]
    submission = request["submission"]
    for key, expected in (("review_id", request["review_id"]), ("task_id", task["task_id"]),
                          ("revision", submission["revision"]),
                          ("manifest_sha256", submission["manifest_sha256"])):
        if result[key] != expected:
            raise ValueError(f"QC result {key} does not match request")
    reviewer = exact_object(result["reviewer"], ("principal", "worker_id", "model", "model_digest"), "reviewer")
    principal = text(authenticated_principal, "authenticated principal", limits.max_text_chars)
    if (reviewer["principal"] != principal or principal.casefold() in
            {task["producer_assignee"].casefold(), task["producer_run_id"].casefold()}):
        raise ValueError("QC reviewer identity is not independent")
    # Only the trusted deployment chooses the accepted worker identity.
    if expected_worker_id not in ("nucbox-qc", "qc") or reviewer["worker_id"] != expected_worker_id:
        raise ValueError("Unexpected QC worker identity")
    text(reviewer["model"], "model identifier", limits.max_text_chars)
    digest(reviewer["model_digest"], "model digest")
    verdict = result["verdict"]
    if verdict not in ("pass", "fail", "blocked"):
        raise ValueError("Invalid QC verdict")
    reviewed_at = integer(result["reviewed_at"], "review timestamp")
    if reviewed_at < submission["submitted_at"] or reviewed_at > now:
        raise ValueError("Invalid QC review timestamp")
    checks = result["deterministic_checks"]
    if not isinstance(checks, list) or len(checks) > limits.max_checks:
        raise ValueError("Invalid QC deterministic checks")
    check_ids = set()
    for check in checks:
        exact_object(check, ("check_id", "status", "evidence_ref"), "QC check")
        key = text(check["check_id"], "QC check ID", 80)
        if key in check_ids or check["status"] not in ("passed", "failed", "not_run"):
            raise ValueError("Invalid or duplicate QC check")
        check_ids.add(key)
        text(check["evidence_ref"], "QC check evidence reference", limits.max_text_chars)
    # A review cannot silently omit a check declared in the submitted package.
    required_checks = {row["check_id"] for row in request["deterministic_evidence"]}
    if verdict == "pass" and not required_checks.issubset(check_ids):
        raise ValueError("Pass verdict omits submitted deterministic checks")
    criteria = result["criteria_results"]
    expected_ids = {row["id"] for row in request["acceptance_criteria"]}
    if not isinstance(criteria, list) or len(criteria) != len(expected_ids):
        raise ValueError("QC result must address every acceptance criterion")
    criterion_states = {}
    for row in criteria:
        exact_object(row, ("criterion_id", "status", "evidence_ref"), "criterion result")
        key = text(row["criterion_id"], "criterion result ID", 80)
        if key not in expected_ids or key in criterion_states:
            raise ValueError("Unknown or duplicate criterion result")
        if row["status"] not in ("satisfied", "violated", "blocked"):
            raise ValueError("Invalid criterion result status")
        text(row["evidence_ref"], "criterion evidence reference", limits.max_text_chars)
        criterion_states[key] = row["status"]
    paths = {row["relative_path"] for row in request["artifacts"]}
    findings = result["findings"]
    if not isinstance(findings, list) or len(findings) > limits.max_findings:
        raise ValueError("Invalid QC findings")
    severities, finding_ids = set(), set()
    for finding in findings:
        exact_object(finding, ("id", "severity", "artifact", "location", "criterion_id", "summary", "evidence_ref"), "finding")
        finding_id = text(finding["id"], "finding ID", 80)
        if finding_id in finding_ids:
            raise ValueError("Duplicate finding ID")
        finding_ids.add(finding_id)
        severity = finding["severity"]
        if severity not in ("critical", "high", "medium", "low", "info"):
            raise ValueError("Invalid finding severity")
        severities.add(severity)
        if finding["artifact"] is not None and relative_path(finding["artifact"], limits) not in paths:
            raise ValueError("Finding references an unsubmitted artifact")
        if finding["location"] is not None:
            text(finding["location"], "finding location", 120)
        if finding["criterion_id"] is not None and finding["criterion_id"] not in expected_ids:
            raise ValueError("Finding references an unknown criterion")
        text(finding["summary"], "finding summary", limits.max_text_chars)
        text(finding["evidence_ref"], "finding evidence reference", limits.max_text_chars)
    limitations = result["limitations"]
    if not isinstance(limitations, list) or len(limitations) > limits.max_limitations:
        raise ValueError("Invalid QC limitations")
    for item in limitations:
        text(item, "QC limitation", limits.max_text_chars)
    states = set(criterion_states.values())
    check_statuses = {row["status"] for row in checks}
    if verdict == "pass" and (states != {"satisfied"} or not checks or check_statuses != {"passed"}
                              or severities.intersection({"critical", "high"})):
        raise ValueError("Pass verdict lacks complete clean evidence")
    if verdict == "fail" and ("violated" not in states and "failed" not in check_statuses
                              or not findings or not severities.difference({"info"})):
        raise ValueError("Fail verdict lacks an evidenced defect")
    if verdict == "blocked" and (not limitations or "violated" in states or "failed" in check_statuses):
        raise ValueError("Blocked verdict lacks a concrete limitation or conflicts with a defect")
    digest(result["result_sha256"], "result digest")
    if result_sha256(result) != result["result_sha256"]:
        raise ValueError("QC result digest mismatch")
    if len(canonical_bytes(result)) > limits.max_payload_bytes:
        raise ValueError("QC result exceeds payload limit")
    return result


def validate_review_result(result, request, *, limits, now, authenticated_principal,
                           expected_worker_id="nucbox-qc"):
    """Bind a verdict to its request and independently authenticated reviewer."""
    try:
        if not isinstance(limits, ValidationLimits):
            raise ValueError("Explicit measured QC limits are required")
        integer(now, "current time")
        return _validate(result, request, limits, now, authenticated_principal, expected_worker_id)
    except Exception as exc:
        logger.warning("QC result rejected (%s)", type(exc).__name__)
        raise
