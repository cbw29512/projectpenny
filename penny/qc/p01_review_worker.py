"""Trusted P01 reviewer entry point using existing native QC components.

Only a qualified runtime with an authenticated reviewer, approved contract
and protected storage may call this. No model-facing tool or new dispatcher.
"""
from dataclasses import dataclass
from hashlib import sha256
import logging
from pathlib import Path
from time import time

from .adapter_config import AdapterConfig
from .common import canonical_bytes, canonical_sha256, relative_path, text
from .execution_criteria import validate_criterion_partition
from .hermes_review_intake import load_native_review
from .inspection import inspect_submission
from .native_review_cycle import run_review_cycle
from .p01_native_check import CANDIDATE, CHECK_ID, run_native_p01_check
from .private_record import read_private_record
from .ollama_transport import strict_json
from .semantic_adapter import SemanticAdapter
from .remote_client import RemoteClient

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class P01ReviewPolicy:
    # Explicit trusted configuration, not a model-generated selection.
    required_check_ids: frozenset
    semantic_map: dict
    execution_map: dict
    model: AdapterConfig
    principal: str


def validate_p01_review_policy(policy, submission_lane, *, limits):
    """Fail before dispatch if the approved contract has no executable review.

    The loader and reviewer share this validation; it cannot select checks
    or reduce an owner-approved criterion set to get a pass.
    """
    try:
        if (type(policy) is not P01ReviewPolicy or type(policy.model) is not AdapterConfig
                or type(policy.required_check_ids) is not frozenset
                or policy.required_check_ids != frozenset({CHECK_ID})):
            raise ValueError("Required P01 check coverage is not implemented")
        approved = dict(submission_lane.criteria)
        if not approved or len(approved) != len(submission_lane.criteria):
            raise ValueError("Missing or duplicate approved criteria")
        text(policy.principal, "independent reviewer principal", limits.max_text_chars)
        validate_criterion_partition(approved, policy.semantic_map,
                                     policy.execution_map, limits=limits)
        paths = submission_lane.approved_paths
        if (type(paths) is not frozenset or CANDIDATE not in paths
                or len(paths) > limits.max_artifacts):
            raise ValueError("Required P01 candidate is not in approved artifacts")
        for path in paths:
            relative_path(path, limits)
        for ids in policy.execution_map.values():
            if not set(ids).issubset(policy.required_check_ids):
                raise ValueError("Required execution criterion has no approved executor")
        # Reject unsatisfiable semantic maps before spending inference or
        # collecting a submission that the independent reviewer cannot inspect.
        for criterion_id, artifacts in policy.semantic_map.items():
            text(criterion_id, "semantic criterion ID", 80)
            if type(artifacts) is not list or not 1 <= len(artifacts) <= limits.max_artifacts:
                raise ValueError("Semantic criterion requires explicit artifacts")
            seen = set()
            for artifact in artifacts:
                path = relative_path(artifact, limits)
                if path not in paths or path in seen:
                    raise ValueError("Unapproved or duplicate semantic artifact")
                seen.add(path)
        return approved
    except Exception as exc:
        logger.warning("P01 review policy refused (%s)", type(exc).__name__)
        raise

def execute_p01_review(conn, task_id, *, submission_lane, review_lane,
                       reviewer_run_id, policy, reference, limits, log_root,
                       receipt_root, good_root, adapter=None):
    """Run the implemented checks and inspection, then derive native verdict.

    Only the currently implemented scripture check is supported here.
    Other required checks, including edition reconciliation if specified,
    must have real trusted executors before this path can be commissioned.
    Never silently drop a required check or substitute a model opinion.
    """
    try:
        approved = validate_p01_review_policy(policy, submission_lane, limits=limits)
        if policy.semantic_map and (not isinstance(adapter, (SemanticAdapter, RemoteClient))
                                    or adapter.config != policy.model):
            raise ValueError("Approved semantic inspector unavailable")
        roots = [Path(p).resolve(strict=True) for p in (submission_lane.workspace,
                 submission_lane.archive_root, log_root, receipt_root, good_root)]
        if any(a.is_relative_to(b) or b.is_relative_to(a)
               for i, a in enumerate(roots) for b in roots[i+1:]):
            raise ValueError("Independent review roots must be disjoint")
        request, artifacts = load_native_review(conn, task_id,
            submission_lane=submission_lane, review_lane=review_lane,
            reviewer_run_id=reviewer_run_id, limits=limits, now=int(time()))
        # Execute the actual pinned checker, never a producer assertion.
        record, report = run_native_p01_check(conn, task_id,
            submission_lane=submission_lane, review_lane=review_lane,
            reviewer_run_id=reviewer_run_id, reference=reference,
            approved_check_ids=policy.required_check_ids, limits=limits, log_root=log_root)
        raw = read_private_record(log_root, record["log_sha256"], max_bytes=limits.max_payload_bytes)
        log = strict_json(raw)
        if (sha256(raw).hexdigest() != record["log_sha256"] or canonical_bytes(log) != raw
                or log["request_sha256"] != canonical_sha256(request)
                or log["reviewer_run_id"] != reviewer_run_id or log["report"] != report
                or log["report"]["status"] != record["status"]
                or any(log[k] != record[k] for k in ("review_id", "task_id", "revision",
                    "manifest_sha256", "check_id", "finished_at"))):
            raise ValueError("Independent P01 execution log does not reconcile")
        observations = []
        for criterion, paths in sorted(policy.semantic_map.items()):
            for path in sorted(paths):
                observations.append(inspect_submission(request, dict(artifacts),
                    criterion_id=criterion, artifact_path=path, approved_criteria=approved,
                    expected_contract_id=submission_lane.contract_id,
                    expected_contract_version=submission_lane.contract_version,
                    adapter=adapter, limits=limits, now=int(time()),
                    required_artifacts_by_criterion=policy.semantic_map,
                    required_checks_by_criterion=policy.execution_map))
        summaries = {}
        if record["status"] == "failed":
            summaries[CHECK_ID] = "Scripture comparison failed: " + ", ".join(report["findings"])
        cfg = policy.model
        evidence = dict(observations=observations, execution_records=[record],
            approved_criteria=approved, required_artifacts_by_criterion=policy.semantic_map,
            required_checks_by_criterion=policy.execution_map,
            required_check_ids=policy.required_check_ids,
            expected_contract_id=submission_lane.contract_id,
            expected_contract_version=submission_lane.contract_version,
            expected_model=cfg.model, expected_model_digest=cfg.model_digest,
            expected_context=cfg.context, expected_think=cfg.think,
            max_output_tokens=cfg.max_output_tokens, authenticated_principal=policy.principal)
        return run_review_cycle(conn, task_id, submission_lane=submission_lane,
            review_lane=review_lane, reviewer_run_id=reviewer_run_id,
            limits=limits, now=int(time()), evidence=evidence, failure_summaries=summaries,
            receipt_root=receipt_root, good_root=good_root)
    except Exception as exc:
        logger.warning("Trusted P01 reviewer stopped (%s)", type(exc).__name__)
        raise
