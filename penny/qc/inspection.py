"""Compose verified submission bytes with the bounded semantic adapter."""
import json
import logging

from .bundle import verify_artifact_bytes
from .common import canonical_bytes, canonical_sha256, relative_path, text
from .semantic_adapter import SemanticAdapter

logger = logging.getLogger(__name__)


def inspect_submission(request, artifacts, *, criterion_id, artifact_path,
                       approved_criteria, expected_contract_id, expected_contract_version,
                       adapter, limits, now):
    """Inspect one artifact against owner-approved criterion text, never producer text."""
    try:
        if not isinstance(adapter, SemanticAdapter):
            raise ValueError("Bounded semantic adapter required")
        request = json.loads(canonical_bytes(request))
        approved_criteria = json.loads(canonical_bytes(approved_criteria))
        contract_id = text(expected_contract_id, "approved contract ID", limits.max_text_chars)
        contract_version = text(expected_contract_version, "approved contract version",
                                limits.max_text_chars)
        submission = request["submission"]
        if (submission["contract_id"] != contract_id
                or submission["contract_version"] != contract_version):
            raise ValueError("Submission contract identity is not owner-approved")
        submitted_criteria = {row["id"]: row["text"] for row in request["acceptance_criteria"]}
        if type(approved_criteria) is not dict or approved_criteria != submitted_criteria:
            raise ValueError("Submitted criteria differ from owner-approved contract")
        verified = verify_artifact_bytes(request, artifacts, limits=limits, now=now)
        path = relative_path(artifact_path, limits)
        if path not in verified:
            raise ValueError("Artifact is not in the verified submission")
        if type(criterion_id) is not str or criterion_id not in approved_criteria:
            raise ValueError("Criterion is not in the approved contract")
        artifact = next(row for row in request["artifacts"] if row["relative_path"] == path)
        identity = {"review_id": request["review_id"],
                    "task_id": request["task"]["task_id"],
                    "revision": submission["revision"],
                    "manifest_sha256": submission["manifest_sha256"],
                    "request_sha256": canonical_sha256(request),
                    "contract_id": contract_id, "contract_version": contract_version,
                    "criterion_id": criterion_id, "artifact_path": path,
                    "artifact_sha256": artifact["sha256"]}
        output = adapter.inspect(approved_criteria[criterion_id], verified[path])
        return {**identity, **output}
    except Exception as exc:
        logger.warning("QC submission inspection rejected (%s)", type(exc).__name__)
        raise
