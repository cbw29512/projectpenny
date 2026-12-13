"""Final evidence gate combining semantic review and independent execution."""
import json
import logging

from .common import canonical_bytes
from .execution_evidence import verify_execution_evidence
from .execution_criteria import validate_criterion_partition, verify_execution_criteria
from .finding_evidence import verify_finding_evidence
from .semantic_evidence import verify_semantic_evidence

logger = logging.getLogger(__name__)


def verify_review_gate(result, request, *, artifacts, observations,
                       required_artifacts_by_criterion, approved_criteria,
                       expected_contract_id, expected_contract_version, execution_records,
                       required_check_ids, expected_model, expected_model_digest,
                       expected_context, expected_think, max_output_tokens,
                       limits, now, authenticated_principal, required_checks_by_criterion=None,
                       expected_worker_id="nucbox-qc", expected_temperature=0.0):
    """Accept a result only when semantic and deterministic evidence both reconcile."""
    try:
        # Snapshot every caller-owned JSON structure once for a consistent review.
        result = json.loads(canonical_bytes(result))
        request = json.loads(canonical_bytes(request))
        observations = json.loads(canonical_bytes(observations))
        execution_records = json.loads(canonical_bytes(execution_records))
        required_artifacts_by_criterion = json.loads(canonical_bytes(
            required_artifacts_by_criterion))
        approved_criteria = json.loads(canonical_bytes(approved_criteria))
        execution_map = json.loads(canonical_bytes(
            {} if required_checks_by_criterion is None else required_checks_by_criterion))
        execution_ids = validate_criterion_partition(approved_criteria,
            required_artifacts_by_criterion, execution_map, limits=limits)
        if type(required_check_ids) not in (set, frozenset):
            raise ValueError("Trusted required check set is missing")
        required_check_ids = frozenset(required_check_ids)
        verify_semantic_evidence(
            result, request, artifacts=artifacts, observations=observations,
            required_artifacts_by_criterion=required_artifacts_by_criterion,
            approved_criteria=approved_criteria,
            expected_contract_id=expected_contract_id,
            expected_contract_version=expected_contract_version,
            expected_model=expected_model, expected_model_digest=expected_model_digest,
            expected_context=expected_context, expected_think=expected_think,
            max_output_tokens=max_output_tokens, limits=limits, now=now,
            authenticated_principal=authenticated_principal, execution_criterion_ids=execution_ids,
            expected_worker_id=expected_worker_id, expected_temperature=expected_temperature)
        verify_execution_evidence(
            result, request, records=execution_records,
            required_check_ids=required_check_ids, limits=limits, now=now,
            authenticated_principal=authenticated_principal, expected_worker_id=expected_worker_id)
        verify_execution_criteria(result, execution_records, execution_map,
                                  required_check_ids=required_check_ids)
        verify_finding_evidence(result, observations, execution_records)
        return True
    except Exception as exc:
        logger.warning("QC final evidence gate rejected (%s)", type(exc).__name__)
        raise
