"""Compose verified submission bytes with the bounded semantic adapter."""
import json
import logging

from .bundle import verify_artifact_bytes
from .common import canonical_bytes, canonical_sha256, relative_path
from .semantic_adapter import SemanticAdapter

logger = logging.getLogger(__name__)


def inspect_submission(request, artifacts, *, criterion_id, artifact_path,
                       adapter, limits, now):
    """Return one observation bound to an exact submission, never a verdict.

    The gateway must independently authenticate the request, resolve the
    owner-approved contract, and enforce artifact provenance before this call.
    """
    try:
        if not isinstance(adapter, SemanticAdapter):
            raise ValueError("Bounded semantic adapter required")
        # Detach caller-owned state so validation and identity use one snapshot.
        request = json.loads(canonical_bytes(request))
        verified = verify_artifact_bytes(request, artifacts, limits=limits, now=now)
        path = relative_path(artifact_path, limits)
        if path not in verified:
            raise ValueError("Artifact is not in the verified submission")
        criteria = {row["id"]: row["text"] for row in request["acceptance_criteria"]}
        if type(criterion_id) is not str or criterion_id not in criteria:
            raise ValueError("Criterion is not in the submitted contract")
        artifact = next(row for row in request["artifacts"] if row["relative_path"] == path)
        identity = {"review_id": request["review_id"],
                    "task_id": request["task"]["task_id"],
                    "revision": request["submission"]["revision"],
                    "manifest_sha256": request["submission"]["manifest_sha256"],
                    "request_sha256": canonical_sha256(request),
                    "contract_id": request["submission"]["contract_id"],
                    "contract_version": request["submission"]["contract_version"],
                    "criterion_id": criterion_id, "artifact_path": path,
                    "artifact_sha256": artifact["sha256"]}
        output = adapter.inspect(criteria[criterion_id], verified[path])
        return {**identity, **output}
    except Exception as exc:
        logger.warning("QC submission inspection rejected (%s)", type(exc).__name__)
        raise
