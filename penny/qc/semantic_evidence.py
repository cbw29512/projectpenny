"""Reconcile semantic observations with exact criteria and immutable artifacts."""
import json
import logging

from .adapter_config import valid_thinking, sampling_evidence
from .bundle import verify_artifact_bytes
from .common import canonical_bytes, canonical_sha256, digest, exact_object, integer, relative_path, text
from .result import validate_review_result

logger = logging.getLogger(__name__)
RECORD_KEYS = ("review_id", "task_id", "revision", "manifest_sha256", "request_sha256",
               "contract_id", "contract_version", "criterion_id", "artifact_path",
               "artifact_sha256", "observation", "model", "model_digest", "context",
               "think", "max_output_tokens", "prompt_eval_count", "eval_count")


def observation_reference(record):
    """Content-address one complete model observation and its submission identity."""
    return "sha256:" + canonical_sha256(record)


def criteria_reference(records):
    """Return one deterministic reference for every observation supporting a criterion."""
    ordered = sorted(records, key=lambda row: row["artifact_path"])
    refs = [{"artifact_path": row["artifact_path"],
             "observation_ref": observation_reference(row)} for row in ordered]
    return "sha256:" + canonical_sha256(refs)


def verify_semantic_evidence(result, request, *, artifacts, observations,
                             required_artifacts_by_criterion, approved_criteria,
                             expected_contract_id, expected_contract_version, expected_model,
                             expected_model_digest, expected_context, expected_think,
                             max_output_tokens, limits, now, authenticated_principal,
                             execution_criterion_ids=frozenset(), expected_worker_id="nucbox-qc",
                             expected_temperature=0.0):
    """Verify semantic criteria; execution criteria are checked by the final gate."""
    try:
        request = json.loads(canonical_bytes(request))
        result = json.loads(canonical_bytes(result))
        observations = json.loads(canonical_bytes(observations))
        required = json.loads(canonical_bytes(required_artifacts_by_criterion))
        approved = json.loads(canonical_bytes(approved_criteria))
        verified = verify_artifact_bytes(request, artifacts, limits=limits, now=now)
        validate_review_result(result, request, limits=limits, now=now,
                               authenticated_principal=authenticated_principal,
                               expected_worker_id=expected_worker_id)
        digest(expected_model_digest, "approved model digest")
        text(expected_model, "approved model", 160)
        if (result["reviewer"]["model"] != expected_model
                or result["reviewer"]["model_digest"] != expected_model_digest):
            raise ValueError("QC result reviewer model differs from approved model")
        if len(canonical_bytes(observations)) > limits.max_payload_bytes:
            raise ValueError("Semantic observations exceed payload limit")
        if (type(expected_context) is not int or expected_context <= 0
                or type(max_output_tokens) is not int or not 0 < max_output_tokens < expected_context
                or not valid_thinking(expected_think)):
            raise ValueError("Invalid approved model settings")
        if type(required) is not dict or type(observations) is not list:
            raise ValueError("Invalid semantic evidence inputs")
        contract_id = text(expected_contract_id, "approved contract ID", limits.max_text_chars)
        contract_version = text(expected_contract_version, "approved contract version", limits.max_text_chars)
        if (request["submission"]["contract_id"] != contract_id
                or request["submission"]["contract_version"] != contract_version):
            raise ValueError("Submission contract identity is not owner-approved")
        criteria_text = {row["id"]: row["text"] for row in request["acceptance_criteria"]}
        criteria = set(criteria_text)
        if type(approved) is not dict or approved != criteria_text:
            raise ValueError("Submitted criteria differ from owner-approved contract")
        if (type(execution_criterion_ids) is not frozenset
                or not execution_criterion_ids.issubset(criteria)
                or set(required) != criteria - execution_criterion_ids):
            raise ValueError("Owner artifact map must cover every criterion assigned to semantic review exactly")
        expected_pairs = set()
        for criterion_id, paths in required.items():
            text(criterion_id, "criterion ID", 80)
            if type(paths) is not list or not 1 <= len(paths) <= limits.max_artifacts:
                raise ValueError("Every criterion needs an explicit artifact allowlist")
            for raw_path in paths:
                path = relative_path(raw_path, limits)
                if path not in verified or (criterion_id, path) in expected_pairs:
                    raise ValueError("Invalid or duplicate required criterion artifact")
                expected_pairs.add((criterion_id, path))
        if len(expected_pairs) > limits.max_criteria * limits.max_artifacts:
            raise ValueError("Semantic evidence coverage exceeds limits")
        if len(observations) != len(expected_pairs):
            raise ValueError("Semantic observations do not cover required artifacts")
        request_digest = canonical_sha256(request)
        descriptors = {row["relative_path"]: row for row in request["artifacts"]}
        grouped = {}
        seen = set()
        sampling = sampling_evidence(expected_temperature)
        for record in observations:
            exact_object(record, RECORD_KEYS + tuple(sampling), "semantic observation")
            expected_identity = {
                "review_id": request["review_id"],
                "task_id": request["task"]["task_id"],
                "revision": request["submission"]["revision"],
                "manifest_sha256": request["submission"]["manifest_sha256"],
                "request_sha256": request_digest,
                "contract_id": request["submission"]["contract_id"],
                "contract_version": request["submission"]["contract_version"],
                "model": expected_model, "model_digest": expected_model_digest,
                "context": expected_context, "think": expected_think,
                "max_output_tokens": max_output_tokens,
                **sampling,
            }
            if any(type(record[key]) is not type(value) or record[key] != value
                   for key, value in expected_identity.items()):
                raise ValueError("Semantic observation identity or model configuration mismatch")
            criterion_id = text(record["criterion_id"], "criterion ID", 80)
            path = relative_path(record["artifact_path"], limits)
            pair = (criterion_id, path)
            if pair not in expected_pairs or pair in seen:
                raise ValueError("Unexpected or duplicate semantic observation")
            descriptor = descriptors[path]
            if record["artifact_sha256"] != descriptor["sha256"]:
                raise ValueError("Semantic observation artifact digest mismatch")
            prompt_tokens = integer(record["prompt_eval_count"], "prompt token count")
            output_tokens = integer(record["eval_count"], "output token count")
            if output_tokens > max_output_tokens or prompt_tokens + output_tokens > expected_context:
                raise ValueError("Semantic observation exceeds model token budget")
            observation = exact_object(record["observation"],
                ("status", "line", "quote", "reason"), "semantic observation result")
            status, line, quote = observation["status"], observation["line"], observation["quote"]
            if status not in ("satisfied", "violated", "blocked"):
                raise ValueError("Invalid semantic observation status")
            text(observation["reason"], "semantic reason", 2000)
            lines = verified[path].decode("utf-8", errors="strict").splitlines()
            if status == "blocked":
                if line is not None or quote != "":
                    raise ValueError("Blocked observation cannot claim source proof")
            elif (type(line) is not int or not 1 <= line <= len(lines)
                  or type(quote) is not str or not quote.strip() or lines[line - 1] != quote):
                raise ValueError("Semantic observation does not match exact artifact line")
            seen.add(pair)
            grouped.setdefault(criterion_id, []).append(record)
        if seen != expected_pairs:
            raise ValueError("Missing required semantic observation")
        results = {row["criterion_id"]: row for row in result["criteria_results"]}
        for criterion_id, rows in grouped.items():
            states = {row["observation"]["status"] for row in rows}
            derived = "violated" if "violated" in states else (
                "blocked" if "blocked" in states else "satisfied")
            if (results[criterion_id]["status"] != derived
                    or results[criterion_id]["evidence_ref"] != criteria_reference(rows)):
                raise ValueError("QC criterion result contradicts semantic observations")
        return True
    except Exception as exc:
        logger.warning("QC semantic evidence rejected (%s)", type(exc).__name__)
        raise
