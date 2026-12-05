"""Bind declared deterministic verdicts to trusted execution evidence."""
import json
import logging

from .common import canonical_bytes, canonical_sha256, digest, exact_object, integer, text
from .result import validate_review_result

logger = logging.getLogger(__name__)


def check_reference(record):
    """Content-address a trusted execution record, not arbitrary model prose."""
    return "sha256:" + canonical_sha256(record)


def verify_execution_evidence(result, request, *, records, required_check_ids,
                              limits, now, authenticated_principal, expected_worker_id="nucbox-qc"):
    """Reconcile QC checks against independently supplied, trusted records.

    The caller MUST load records from the restricted execution adapter, and
    required_check_ids from the owner-approved versioned contract. Neither
    may come from the model or producer. The adapter must verify log bytes,
    runner identity and sandbox provenance before supplying records here.
    This is a pure validation gate, not authentication or a scheduler.
    """
    try:
        # Freeze the reviewed state against caller mutation during validation.
        result = json.loads(canonical_bytes(result))
        request = json.loads(canonical_bytes(request))
        if type(records) is list:
            records = [json.loads(canonical_bytes(row)) for row in records]
        if type(required_check_ids) in (set, frozenset):
            required_check_ids = frozenset(required_check_ids)
        validate_review_result(result, request, limits=limits, now=now,
                               authenticated_principal=authenticated_principal,
                               expected_worker_id=expected_worker_id)
        if type(required_check_ids) is not frozenset:
            raise ValueError("Trusted required check set is missing")
        if len(required_check_ids) > limits.max_checks:
            raise ValueError("Required checks exceed limit")
        for key in required_check_ids:
            text(key, "required check ID", 80)
        if type(records) is not list or len(records) > limits.max_checks:
            raise ValueError("Invalid trusted execution record set")
        indexed = {}
        for record in records:
            exact_object(record, ("review_id", "task_id", "revision", "manifest_sha256",
                         "check_id", "status", "log_sha256", "finished_at"), "execution record")
            for key in ("review_id", "task_id", "revision", "manifest_sha256"):
                if record[key] != result[key]:
                    raise ValueError("Execution record submission mismatch")
            key = text(record["check_id"], "execution check ID", 80)
            if key in indexed or record["status"] not in ("passed", "failed", "not_run"):
                raise ValueError("Invalid or duplicate execution record")
            finished = integer(record["finished_at"], "execution timestamp")
            if not request["submission"]["submitted_at"] <= finished <= result["reviewed_at"]:
                raise ValueError("Execution timestamp outside review interval")
            if record["status"] == "not_run":
                if record["log_sha256"] is not None:
                    raise ValueError("Unrun check cannot have execution digest")
            else:
                digest(record["log_sha256"], "execution log digest")
            indexed[key] = record

        claimed = {row["check_id"]: row for row in result["deterministic_checks"]}
        if set(claimed) != set(indexed):
            raise ValueError("Result and trusted execution check sets differ")
        for key, row in claimed.items():
            actual = indexed[key]
            if row["status"] != actual["status"] or row["evidence_ref"] != check_reference(actual):
                raise ValueError("QC check contradicts trusted execution evidence")

        if result["verdict"] == "pass":
            if not required_check_ids or not required_check_ids.issubset(indexed):
                raise ValueError("Pass lacks owner-required execution coverage")
            if any(row["status"] != "passed" for row in indexed.values()):
                raise ValueError("Pass lacks successful independent checks")
        return True
    except Exception as exc:
        logger.warning("QC execution evidence rejected (%s)", type(exc).__name__)
        raise
