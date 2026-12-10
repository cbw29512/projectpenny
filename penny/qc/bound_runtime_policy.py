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
from .p01_edition import LIVE_P01_TASK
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
        web_schema = schema == "penny.native-web-policy/v1"
        brief_schema = schema in ("penny.native-text-policy/v2","penny.native-remote-text-policy/v2")
        remote_schema = schema in ("penny.native-remote-policy/v1",
            "penny.native-remote-text-policy/v1","penny.native-remote-text-policy/v2")
        exact_object(row,
            ("schema", "board", "task_id", "db", "submission", "review", "limits",
             "review_policy", "reference", "artifact_kinds", "log_root",
             "receipt_root", "good_root") + (("remote",) if remote_schema else ())
             + (("browser",) if web_schema else ())
             + (("project_brief",) if brief_schema else ())
             + (("production_learning_scope",) if brief_schema and "production_learning_scope" in row else ())
             + (("production_reference_context",) if brief_schema and "production_reference_context" in row else ()),
             "native deployment policy")
        if (row["schema"] not in ("penny.native-policy/v1", "penny.native-text-policy/v1",
                                  "penny.native-remote-policy/v1","penny.native-remote-text-policy/v1",
                                  "penny.native-text-policy/v2","penny.native-remote-text-policy/v2",
                                  "penny.native-web-policy/v1")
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
        policy = dict(row["review_policy"])
        policy["required_check_ids"] = frozenset(policy["required_check_ids"])
        policy["model"] = AdapterConfig(**policy["model"])
        is_text = brief_schema or schema in ("penny.native-text-policy/v1","penny.native-remote-text-policy/v1")
        if web_schema:
            policy = WebReviewPolicy(**policy)
            reference = row["reference"]
        elif is_text:
            if task_id == LIVE_P01_TASK:
                raise ValueError("P01 cannot use text-only contract")
            policy = TextReviewPolicy(**policy)
            reference = row["reference"]
        else:
            policy = P01ReviewPolicy(**policy)
            reference = dict(row["reference"])
            for field in ("source", "comparison"):
                reference[field] = base64.b64decode(reference[field], validate=True)
            if reference.get("owner_key") is not None:
                reference["owner_key"] = base64.b64decode(reference["owner_key"], validate=True)
            reference = P01Reference(**reference)
        if (lane.board != row["board"] or review.board != lane.board
                or lane.producer_profile != "penny" or lane.reviewer_profile != review.reviewer_profile
                or review.reviewer_profile != "qc"
                or review.worker_id != ("nucbox-qc" if remote_schema else "qc")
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
        # The same executable coverage gate runs before producer inference
        # and at review. Unsupported policies must not strand finished work.
        browser = None
        if web_schema:
            validate_web_policy(policy,lane,reference,task_id=task_id,limits=limits)
            browser = parse_browser_reference(row["browser"],task_id=task_id,
                                              policy_root=root,protected_paths=paths)
            # Keep the candidate policy held until the independent commissioning
            # gate is implemented. Parsing is not permission to run HTML.
            raise ValueError("Browser host commissioning not established")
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
            if "production_reference_context" in row else None,browser)
    except Exception as exc:
        logger.warning("Native policy unavailable (%s)", type(exc).__name__)
        raise
