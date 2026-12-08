"""Private deployment policy for the native worker boundary.

No policy is generated from task/model text. Deployment must provision the
root, interpreter/import path and OS/sandbox isolation outside agent control.
"""
from dataclasses import dataclass
import base64
from hashlib import sha256
import logging
from pathlib import Path

from .adapter_config import AdapterConfig
from .common import ValidationLimits, canonical_sha256, exact_object, digest
from .execution_criteria import validate_criterion_partition
from .p01_scripture_check import MAX_BYTES, verify_reference
from .hermes_review import NativeReviewLane
from .hermes_submission import NativeSubmissionLane
from .ollama_transport import strict_json
from .p01_native_check import P01Reference
from .p01_review_worker import P01ReviewPolicy
from .private_record import read_private_record

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class BoundPolicy:
    db: str
    submission: NativeSubmissionLane
    review: NativeReviewLane
    limits: ValidationLimits
    review_policy: P01ReviewPolicy
    reference: P01Reference
    artifact_kinds: dict
    log_root: str
    receipt_root: str
    good_root: str


def load_policy(task_id, *, root=None):
    """Read a protected per-task policy; no environment/model path override.

    The fixed service account HOME and all protected roots must be verified
    by deployment. The optional root is for trusted callers/tests only.
    """
    try:
        root = Path.home() / ".penny-native" if root is None else Path(root)
        key = canonical_sha256({"board": "penny-business", "task_id": task_id})
        row = exact_object(strict_json(read_private_record(root, key, max_bytes=8*1024*1024)),
            ("schema", "board", "task_id", "db", "submission", "review", "limits",
             "review_policy", "reference", "artifact_kinds", "log_root",
             "receipt_root", "good_root"), "native deployment policy")
        if (row["schema"] != "penny.native-policy/v1" or row["board"] != "penny-business"
                or row["task_id"] != task_id):
            raise ValueError("Native policy identity mismatch")
        sub = dict(row["submission"])
        sub["approved_paths"] = frozenset(sub["approved_paths"])
        sub["criteria"] = tuple(tuple(pair) for pair in sub["criteria"])
        lane = NativeSubmissionLane(**sub)
        review = NativeReviewLane(**row["review"])
        limits = ValidationLimits(**row["limits"])
        policy = dict(row["review_policy"])
        policy["required_check_ids"] = frozenset(policy["required_check_ids"])
        policy["model"] = AdapterConfig(**policy["model"])
        policy = P01ReviewPolicy(**policy)
        reference = dict(row["reference"])
        for field in ("source", "comparison"):
            reference[field] = base64.b64decode(reference[field], validate=True)
        reference = P01Reference(**reference)
        if (lane.board != row["board"] or review.board != lane.board
                or lane.producer_profile != "penny" or lane.reviewer_profile != review.reviewer_profile
                or review.reviewer_profile != "qc" or review.worker_id != "qc"
                or review.good_workspace is not None or type(review.correction_limit) is not int
                or review.correction_limit < 0
                or set(row["artifact_kinds"]) != lane.approved_paths):
            raise ValueError("Unapproved native deployment lane")
        paths = [row["db"], lane.workspace, lane.archive_root, row["log_root"],
                 row["receipt_root"], row["good_root"], str(root)]
        for path in paths:
            p = Path(path)
            if not p.is_absolute() or p.resolve(strict=True) != p:
                raise ValueError("Noncanonical native deployment path")
        # No policy, DB or private evidence root may overlap the producer.
        resolved = [Path(p) for p in paths]
        for i, a in enumerate(resolved):
            for b in resolved[i+1:]:
                if a.is_relative_to(b) or b.is_relative_to(a):
                    raise ValueError("Native policy/storage roots overlap")
        if not Path(row["db"]).is_file() or not Path(lane.workspace).is_dir():
            raise ValueError("Missing native DB or workspace")
        approved = dict(lane.criteria)
        if len(approved) != len(lane.criteria):
            raise ValueError("Duplicate approved criteria")
        validate_criterion_partition(approved, policy.semantic_map,
                                     policy.execution_map, limits=limits)
        for ids in policy.execution_map.values():
            if not set(ids).issubset(policy.required_check_ids):
                raise ValueError("Unapproved execution check")
        digest(reference.source_sha256, "approved source digest")
        if not 0 < len(reference.source) <= MAX_BYTES or sha256(reference.source).hexdigest() != reference.source_sha256:
            raise ValueError("Invalid approved source bytes")
        if not 0 < len(reference.comparison) <= MAX_BYTES:
            raise ValueError("Invalid approved comparison bytes")
        verify_reference(reference.comparison, reference.comparison_sha256)
        return BoundPolicy(row["db"], lane, review, limits, policy, reference,
            row["artifact_kinds"], row["log_root"], row["receipt_root"], row["good_root"])
    except Exception as exc:
        logger.warning("Native policy unavailable (%s)", type(exc).__name__)
        raise
