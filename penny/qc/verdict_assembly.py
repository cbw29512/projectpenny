"""Derive the existing QC result schema from trusted evidence, not model verdicts."""
import json
import logging

from .common import canonical_bytes, text
from .execution_criteria import execution_criteria_reference, validate_criterion_partition
from .execution_evidence import check_reference
from .result import result_sha256
from .review_gate import verify_review_gate
from .semantic_evidence import criteria_reference, observation_reference

logger = logging.getLogger(__name__)


def _criterion_state(states, *, failed, blocked):
    if failed in states:
        return "violated"
    if blocked in states:
        return "blocked"
    return "satisfied"


def assemble_verdict(request, *, evidence, expected_worker_id, failure_summaries):
    """Return a gate-verified result; no inference, filesystem or task mutation.

    Evidence and deterministic failure summaries must be collected by the
    authenticated independent runner. The complete existing evidence gate
    still validates every identity, source quote, check and approved criterion.
    """
    try:
        limits = evidence["limits"]
        request = json.loads(canonical_bytes(request))
        observations = json.loads(canonical_bytes(evidence["observations"]))
        records = json.loads(canonical_bytes(evidence["execution_records"]))
        summaries = json.loads(canonical_bytes(failure_summaries))
        approved = evidence["approved_criteria"]
        semantic_map = evidence["required_artifacts_by_criterion"]
        execution_map = evidence.get("required_checks_by_criterion") or {}
        validate_criterion_partition(approved, semantic_map, execution_map, limits=limits)
        indexed = {r["check_id"]: r for r in records}
        required = evidence["required_check_ids"]
        if (type(required) not in (set, frozenset) or not required
                or len(indexed) != len(records) or set(indexed) != required):
            raise ValueError("Independent execution coverage is incomplete or duplicated")
        failed_ids = {r["check_id"] for r in records if r["status"] == "failed"}
        if type(summaries) is not dict or set(summaries) != failed_ids:
            raise ValueError("Every failed check requires its actual trusted diagnostic")
        criteria, findings, limitations = [], [], []
        # Deterministic ordering makes repeated assembly reproducible.
        for key in sorted(approved):
            if key in execution_map:
                rows = [indexed[c] for c in execution_map[key]]
                state = _criterion_state({r["status"] for r in rows},
                                         failed="failed", blocked="not_run")
                ref = execution_criteria_reference(rows)
            else:
                rows = sorted((r for r in observations if r["criterion_id"] == key),
                              key=lambda r: r["artifact_path"])
                if not rows:
                    raise ValueError("Missing semantic criterion observations")
                state = _criterion_state({r["observation"]["status"] for r in rows},
                                         failed="violated", blocked="blocked")
                ref = criteria_reference(rows)
            criteria.append({"criterion_id": key, "status": state, "evidence_ref": ref})
        for r in sorted(observations, key=lambda r: (r["criterion_id"], r["artifact_path"])):
            obs = r["observation"]
            if obs["status"] == "violated":
                findings.append({"id": f"finding-{len(findings)+1}", "severity": "high",
                    "artifact": r["artifact_path"], "location": str(obs["line"]),
                    "criterion_id": r["criterion_id"], "summary": obs["reason"],
                    "evidence_ref": observation_reference(r)})
            elif obs["status"] == "blocked":
                limitations.append(f"{r['criterion_id']} / {r['artifact_path']}: {obs['reason']}")
        for key in sorted(indexed):
            row = indexed[key]
            if row["status"] == "failed":
                findings.append({"id": f"finding-{len(findings)+1}", "severity": "high",
                    "artifact": None, "location": None, "criterion_id": None,
                    "summary": text(summaries[key], "trusted failure diagnostic", limits.max_text_chars),
                    "evidence_ref": check_reference(row)})
            elif row["status"] == "not_run":
                limitations.append(f"Independent check unavailable: {key}")
        verdict = "fail" if findings else ("blocked" if limitations else "pass")
        sub = request["submission"]
        result = {"schema_version": 1, "review_id": request["review_id"],
            "task_id": request["task"]["task_id"], "revision": sub["revision"],
            "manifest_sha256": sub["manifest_sha256"],
            "reviewer": {"principal": evidence["authenticated_principal"],
                         "worker_id": expected_worker_id, "model": evidence["expected_model"],
                         "model_digest": evidence["expected_model_digest"]},
            "verdict": verdict, "reviewed_at": evidence["now"],
            "deterministic_checks": [{"check_id": key, "status": indexed[key]["status"],
                "evidence_ref": check_reference(indexed[key])} for key in sorted(indexed)],
            "criteria_results": criteria, "findings": findings, "limitations": limitations}
        result["result_sha256"] = result_sha256(result)
        # Do not duplicate the acceptance policy: the existing gate is final.
        verify_review_gate(result, request, expected_worker_id=expected_worker_id, **evidence)
        return result
    except Exception as exc:
        logger.warning("QC verdict assembly refused (%s)", type(exc).__name__)
        raise
