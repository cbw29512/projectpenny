"""Shared review intent/receipt identity and exact native transition reason."""
from .common import canonical_bytes, canonical_sha256
from .private_record import persist_private_record


def intent_key(board, task_id, reviewer_run_id):
    return canonical_sha256({"board": board, "task_id": task_id,
                             "reviewer_run_id": reviewer_run_id})


def transition_reason(plan, result):
    ref = "QC result sha256:" + plan.result_sha256
    findings = [f"{row['id']}: {row['summary']}" for row in result["findings"]
                if row["id"] in plan.finding_ids]
    return "; ".join([plan.reason, *findings, *plan.limitations, ref])


def persist_applied(root, key, intent, applied):
    # Native evidence must already be established by the trusted caller.
    receipt = {"schema": "penny.review-applied/v1", "intent_id": key,
               "intent_sha256": canonical_sha256(intent), "native": applied}
    applied_key = canonical_sha256({"intent_id": key, "kind": "applied"})
    # A recovered exact receipt must be identical to the original receipt.
    persist_private_record(root, applied_key, canonical_bytes(receipt))
    return {**applied, "intent_id": key, "receipt_sha256": canonical_sha256(receipt)}
