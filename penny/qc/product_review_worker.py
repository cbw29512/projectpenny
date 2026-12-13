"""Shared native product review orchestration for trusted checker adapters."""
import logging
from pathlib import Path
from .hermes_review_intake import load_native_review
from .inspection import inspect_submission
from .native_review_cycle import run_review_cycle
from .semantic_adapter import SemanticAdapter
from .remote_client import RemoteClient
from .inspection_order import InspectionPriority, ordered_ids

logger = logging.getLogger(__name__)


def execute_product_review(conn, task_id, *, submission_lane, review_lane,
                           reviewer_run_id, policy, approved, limits, log_root,
                           receipt_root, good_root, adapter, execute_check,
                           verify_log, clock, inspection_priority=None):
    """Trusted caller validates contract and supplies installed check/log adapters.

    No executable command or callback can come from agent input.
    """
    try:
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
            reviewer_run_id=reviewer_run_id, limits=limits, now=int(clock()))
        priority = InspectionPriority() if inspection_priority is None else inspection_priority
        if type(priority) is not InspectionPriority:
            raise ValueError("Invalid trusted inspection priority")
        check_order=ordered_ids(policy.required_check_ids,priority.check_ids)
        criterion_order=ordered_ids(policy.semantic_map,priority.criterion_ids)
        records, summaries = [], {}
        for check_id in check_order:
            record, report, failure_summary = execute_check(check_id)
            if record["check_id"] != check_id:
                raise ValueError("Independent checker returned foreign check")
            if verify_log(record, report, request) is not True:
                raise ValueError("Independent log was not verified")
            records.append(record)
            if record["status"] == "failed":
                summaries[check_id] = failure_summary
        observations = []
        for criterion in criterion_order:
            for path in sorted(policy.semantic_map[criterion]):
                observations.append(inspect_submission(request, dict(artifacts),
                    criterion_id=criterion, artifact_path=path, approved_criteria=approved,
                    expected_contract_id=submission_lane.contract_id,
                    expected_contract_version=submission_lane.contract_version,
                    adapter=adapter, limits=limits, now=int(clock()),
                    required_artifacts_by_criterion=policy.semantic_map,
                    required_checks_by_criterion=policy.execution_map))
        cfg = policy.model
        evidence = dict(observations=observations, execution_records=records,
            approved_criteria=approved, required_artifacts_by_criterion=policy.semantic_map,
            required_checks_by_criterion=policy.execution_map,
            required_check_ids=policy.required_check_ids,
            expected_contract_id=submission_lane.contract_id,
            expected_contract_version=submission_lane.contract_version,
            expected_model=cfg.model, expected_model_digest=cfg.model_digest,
            expected_context=cfg.context, expected_think=cfg.think,
            max_output_tokens=cfg.max_output_tokens, authenticated_principal=policy.principal)
        if cfg.temperature != 0.0:
            evidence["expected_temperature"] = cfg.temperature
        return run_review_cycle(conn, task_id, submission_lane=submission_lane,
            review_lane=review_lane, reviewer_run_id=reviewer_run_id,
            limits=limits, now=int(clock()), evidence=evidence, failure_summaries=summaries,
            receipt_root=receipt_root, good_root=good_root)
    except Exception as exc:
        logger.warning("Trusted product review stopped (%s)", type(exc).__name__)
        raise
