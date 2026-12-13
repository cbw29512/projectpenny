"""Private deployment policy for the native worker boundary.

No policy is generated from task/model text. Deployment must provision the
root, interpreter/import path and OS/sandbox isolation outside agent control.
"""
from dataclasses import dataclass
from hashlib import sha256
import logging
from pathlib import Path

from .bound_policy_family import decode_review_family
from .bound_policy_paths import validate_lane_paths
from .common import ValidationLimits, canonical_sha256, exact_object, digest
from .p01_scripture_check import MAX_BYTES, verify_reference
from .hermes_review import NativeReviewLane
from .hermes_submission import NativeSubmissionLane
from .ollama_transport import strict_json
from .p01_native_check import P01Reference
from .p01_review_worker import P01ReviewPolicy, validate_p01_review_policy
from .private_record import read_private_record
from .text_review_worker import TextReviewPolicy, validate_text_policy
from .web_review_worker import WebReviewPolicy, validate_web_policy
from .browser_credentials import BrowserReference, parse_browser_reference
from .browser_commissioning import BrowserCommissioning, parse_commissioning
from .reviewer_credentials import ReviewerReference, parse_reference
from .project_review_brief import contextualize_criteria
from .production_learning_scope import ProductionLearningScope, parse_production_scope

from .production_reference_context import ProductionReferenceContext, parse_reference_context

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class BoundPolicy:
    db: str
    submission: NativeSubmissionLane
    review: NativeReviewLane
    limits: ValidationLimits
    review_policy: P01ReviewPolicy | TextReviewPolicy | WebReviewPolicy
    reference: P01Reference | list | dict
    artifact_kinds: dict
    log_root: str
    receipt_root: str
    good_root: str
    remote: ReviewerReference | None = None
    production_learning_scope: ProductionLearningScope | None = None
    production_reference_context: ProductionReferenceContext | None = None
    browser_link: BrowserReference | None = None
    browser_commissioning: BrowserCommissioning | None = None


def load_policy(task_id, *, root=None):
    """Read a protected per-task policy; no environment/model path override.

    The fixed service account HOME and all protected roots must be verified
    by deployment. The optional root is for trusted callers/tests only.
    """
    try:
        root = Path.home() / ".penny-native" if root is None else Path(root)
        key = canonical_sha256({"board": "penny-business", "task_id": task_id})
        row = strict_json(read_private_record(root, key, max_bytes=8*1024*1024))
        return validate_policy(row, task_id, root=root)
    except Exception as exc:
        logger.warning("Native policy unavailable (%s)", type(exc).__name__)
        raise


def validate_policy(row, task_id, *, root):
    """Validate owner-supplied candidate bytes before publishing a migrated policy."""
    try:
        root = Path(root)
        schema = row.get("schema") if isinstance(row,dict) else None
        web_schema = schema in ("penny.native-web-policy/v1", "penny.native-web-policy/v2")
        commissioned_web = schema == "penny.native-web-policy/v2"
        brief_schema = schema in ("penny.native-text-policy/v2","penny.native-remote-text-policy/v2")
        remote_schema = schema in ("penny.native-remote-policy/v1",
            "penny.native-remote-text-policy/v1","penny.native-remote-text-policy/v2")
        exact_object(row,
            ("schema", "board", "task_id", "db", "submission", "review", "limits",
             "review_policy", "reference", "artifact_kinds", "log_root",
             "receipt_root", "good_root") + (("remote",) if remote_schema else ())
             + (("browser",) if web_schema else ())
             + (("commissioning",) if commissioned_web else ())
             + (("project_brief",) if brief_schema else ())
             + (("production_learning_scope",) if brief_schema and "production_learning_scope" in row else ())
             + (("production_reference_context",) if brief_schema and "production_reference_context" in row else ()),
             "native deployment policy")
        if (row["schema"] not in ("penny.native-policy/v1", "penny.native-text-policy/v1",
                                  "penny.native-remote-policy/v1","penny.native-remote-text-policy/v1",
                                  "penny.native-text-policy/v2","penny.native-remote-text-policy/v2",
                                  "penny.native-web-policy/v1", "penny.native-web-policy/v2")
                or row["board"] != "penny-business"
                or row["task_id"] != task_id):
            raise ValueError("Native policy identity mismatch")
        sub = dict(row["submission"])
        sub["approved_paths"] = frozenset(sub["approved_paths"])
        sub["criteria"] = tuple(tuple(pair) for pair in sub["criteria"])
        limits = ValidationLimits(**row["limits"])
        if brief_schema:
            sub["criteria"] = contextualize_criteria(row["project_brief"],task_id=task_id,
                contract_id=sub["contract_id"],contract_version=sub["contract_version"],
                criteria=sub["criteria"],semantic_ids=frozenset(row["review_policy"]["semantic_map"]),
                limits=limits)
        lane = NativeSubmissionLane(**sub)
        review = NativeReviewLane(**row["review"])
        policy, reference, is_text = decode_review_family(row, task_id,
            schema=schema, web_schema=web_schema, brief_schema=brief_schema)
        paths = validate_lane_paths(row, lane, review, root, remote_schema=remote_schema)
        # The same executable coverage gate runs before producer inference
        # and at review. Unsupported policies must not strand finished work.
        browser = commissioning = None
        if web_schema:
            validate_web_policy(policy,lane,reference,task_id=task_id,limits=limits)
            browser = parse_browser_reference(row["browser"],task_id=task_id,
                                              policy_root=root,protected_paths=paths)
            # Legacy candidate policies remain held. Only an explicit owner-
            # approved v2 policy can bind commissioning to this exact route.
            if not commissioned_web:
                raise ValueError("Browser host commissioning not established")
            commissioning = parse_commissioning(row["commissioning"], browser)
        elif is_text:
            validate_text_policy(policy,lane,reference,task_id=task_id,limits=limits)
        else:
            validate_p01_review_policy(policy, lane, limits=limits, task_id=task_id, reference=reference)
            digest(reference.source_sha256, "approved source digest")
            if not 0 < len(reference.source) <= MAX_BYTES or sha256(reference.source).hexdigest() != reference.source_sha256:
                raise ValueError("Invalid approved source bytes")
            if not 0 < len(reference.comparison) <= MAX_BYTES:
                raise ValueError("Invalid approved comparison bytes")
            verify_reference(reference.comparison, reference.comparison_sha256)
        remote = None
        if remote_schema:
            if not policy.semantic_map:
                raise ValueError("Remote reviewer requires actual semantic criteria")
            remote = parse_reference(row["remote"], task_id=task_id, policy_root=root,
                                     workspace=lane.workspace, protected_paths=paths)
        return BoundPolicy(row["db"], lane, review, limits, policy, reference,
            row["artifact_kinds"], row["log_root"], row["receipt_root"], row["good_root"],remote,
            parse_production_scope(row["production_learning_scope"],task_id)
            if "production_learning_scope" in row else None,
            parse_reference_context(row["production_reference_context"], task_id=task_id,
                contract_id=lane.contract_id, contract_version=lane.contract_version)
            if "production_reference_context" in row else None,browser,commissioning)
    except Exception as exc:
        logger.warning("Native policy unavailable (%s)", type(exc).__name__)
        raise
