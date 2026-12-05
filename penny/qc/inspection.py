"""Compose verified submission bytes with the bounded semantic adapter."""
import json
import logging

from .bundle import verify_artifact_bytes
from .common import canonical_bytes, canonical_sha256, relative_path, text
from .semantic_adapter import SemanticAdapter
from .remote_client import RemoteClient
from .execution_criteria import validate_criterion_partition

logger = logging.getLogger(__name__)


def inspect_submission(request, artifacts, *, criterion_id, artifact_path,
                       approved_criteria, expected_contract_id, expected_contract_version,
                       adapter, limits, now, required_artifacts_by_criterion=None, required_checks_by_criterion=None):
    """Inspect one artifact against owner-approved criterion text, never producer text."""
    try:
        if not isinstance(adapter, (SemanticAdapter, RemoteClient)):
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
        if isinstance(adapter, RemoteClient):
            approved_map = json.loads(canonical_bytes(required_artifacts_by_criterion))
            execution_map = json.loads(canonical_bytes(
                {} if required_checks_by_criterion is None else required_checks_by_criterion))
            validate_criterion_partition(approved_criteria, approved_map, execution_map, limits=limits)
            if criterion_id not in approved_map:
                raise ValueError("Execution criterion cannot be inspected by the model")
            for paths in approved_map.values():
                if (type(paths) is not list or not 1 <= len(paths) <= limits.max_artifacts
                        or any(relative_path(p, limits) not in verified for p in paths)
                        or len(set(paths)) != len(paths)):
                    raise ValueError("Invalid owner-approved artifact mapping")
            if path not in approved_map[criterion_id]:
                raise ValueError("Artifact is not approved for this criterion")
        artifact = next(row for row in request["artifacts"] if row["relative_path"] == path)
        identity = {"review_id": request["review_id"],
                    "task_id": request["task"]["task_id"],
                    "revision": submission["revision"],
                    "manifest_sha256": submission["manifest_sha256"],
                    "request_sha256": canonical_sha256(request),
                    "contract_id": contract_id, "contract_version": contract_version,
                    "criterion_id": criterion_id, "artifact_path": path,
                    "artifact_sha256": artifact["sha256"]}
        if isinstance(adapter, RemoteClient):
            output = adapter.inspect(request['review_id'], approved_criteria[criterion_id], verified[path])
        else:
            output = adapter.inspect(approved_criteria[criterion_id], verified[path])
        return {**identity, **output}
    except Exception as exc:
        logger.warning("QC submission inspection rejected (%s)", type(exc).__name__)
        raise
