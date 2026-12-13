"""Prepare protected native text policy candidates using existing playbook context.

No live policy write or board mutation. The resulting exact bytes must pass
the installed validator and existing owner-approved provisioning transaction.
"""
from copy import deepcopy
import logging

from penny.qc.common import canonical_bytes, canonical_sha256
from penny.qc.production_reference_context import parse_reference_context
from scripts.compile_playbook_references import compile_references

logger = logging.getLogger(__name__)
SUPPORTED = frozenset(("penny.native-text-policy/v2",
                       "penny.native-remote-text-policy/v2"))


def prepare_candidate(row, *, repo, revision, families, validate, policy_root):
    """Bind selected producer guidance to an existing approved contract candidate."""
    try:
        if type(row) is not dict or row.get("schema") not in SUPPORTED:
            raise ValueError("Existing v2 text policy required")
        candidate = deepcopy(row)
        task_id = candidate["task_id"]
        lane = candidate["submission"]
        scope = dict(task_id=task_id, contract_id=lane["contract_id"],
                     contract_version=lane["contract_version"])
        generated = compile_references(repo, revision, families, **scope)
        previous = candidate.get("production_reference_context")
        if previous is not None:
            parse_reference_context(previous, **scope)
            # Preserve every previously approved excerpt; reject replacements.
            refs = {r["reference_id"]: r for r in previous["references"]}
            for item in generated["references"]:
                key = item["reference_id"]
                if key in refs and refs[key] != item:
                    raise ValueError("Existing reference differs; explicit migration required")
                refs[key] = item
            generated["references"] = list(refs.values())
            generated["max_context_bytes"] = previous["max_context_bytes"]
        parse_reference_context(generated, **scope)
        candidate["production_reference_context"] = generated
        validate(candidate, task_id, root=policy_root)
        raw = canonical_bytes(candidate)
        return raw, canonical_sha256(candidate)
    except Exception as exc:
        logger.warning("Playbook policy candidate refused (%s)", type(exc).__name__)
        raise
