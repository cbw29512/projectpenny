"""Build a native request from the approved workspace, not a model manifest."""
from hashlib import sha256
import logging
from uuid import NAMESPACE_URL, uuid5

from .common import canonical_sha256
from .request import manifest_sha256, validate_review_request
from .workspace_capture import snapshot_workspace

logger = logging.getLogger(__name__)


def build_request(task_id, run_id, *, lane, artifact_kinds, limits, now):
    """Snapshot a content-addressed revision (SHA-256 of the artifact manifest).

    This identifies exact deliverable bytes, not a claimed Git commit.
    The existing submit adapter recaptures and verifies every byte before
    native review. Independent checks are not asserted by the producer.
    """
    try:
        if set(artifact_kinds) != lane.approved_paths:
            raise ValueError("Manifest kinds differ from approved paths")
        captured = snapshot_workspace(lane.workspace, lane.approved_paths, limits=limits)
        artifacts = [{"relative_path": path, "size_bytes": len(raw),
                      "sha256": sha256(raw).hexdigest(), "kind": artifact_kinds[path]}
                     for path, raw in sorted(captured.items())]
        manifest = manifest_sha256(artifacts)
        identity = {"board": lane.board, "task_id": task_id,
                    "producer_assignee": lane.producer_profile, "producer_run_id": str(run_id)}
        review_id = str(uuid5(NAMESPACE_URL, canonical_sha256({"task": identity, "manifest": manifest})))
        request = {"schema_version": 1, "review_id": review_id, "task": identity,
            "submission": {"revision": manifest, "manifest_sha256": manifest,
                "submitted_at": now, "contract_id": lane.contract_id,
                "contract_version": lane.contract_version},
            "artifacts": artifacts, "acceptance_criteria": [
                {"id": key, "text": value} for key, value in lane.criteria],
            "deterministic_evidence": []}
        return validate_review_request(request, limits=limits, now=now)
    except Exception as exc:
        logger.warning("Native manifest creation refused (%s)", type(exc).__name__)
        raise
