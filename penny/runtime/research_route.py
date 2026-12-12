"""Protected Research route, opened only for an authenticated native turn.

An application reference does not establish OS containment. Deployment must
independently qualify the dedicated account, forced command and private paths.
"""
from dataclasses import dataclass
from functools import partial
from hashlib import sha256
import logging
from pathlib import Path

from penny.qc.adapter_config import AdapterConfig
from penny.qc.common import canonical_sha256, digest, exact_object
from penny.qc.ollama_transport import strict_json
from penny.qc.private_record import read_private_record
from penny.runtime.research_ssh import parse_link, send
from penny.runtime.research_wire import exchange
from penny.runtime.research_capture import retrieve

logger = logging.getLogger(__name__)
SCHEMA = "penny.remote-research/v1"


@dataclass(frozen=True)
class ResearchReference:
    task_id: str
    credential_sha256: str
    root: Path
    policy_root: Path


def parse_reference(row, *, task_id, policy_root, workspace, archive_root):
    """Resolve a fixed sibling directory, without reading credentials."""
    try:
        exact_object(row, ("credential_sha256",), "Research reference")
        fingerprint = digest(row["credential_sha256"], "Research credential record")
        policy_root = Path(policy_root)
        root = policy_root.parent/".penny-research-link"
        if not root.is_absolute() or root.resolve(strict=False) != root:
            raise ValueError("Noncanonical Research credential root")
        for value in (workspace, archive_root, policy_root,
                      policy_root.parent/".penny-reviewer"):
            path = Path(value)
            if root.is_relative_to(path) or path.is_relative_to(root):
                raise ValueError("Research credential root overlaps protected storage")
        return ResearchReference(task_id, fingerprint, root, policy_root)
    except Exception as exc:
        logger.warning("Research reference refused (%s)", type(exc).__name__)
        raise


def route_key(task_id):
    return canonical_sha256({"board": "penny-business", "task_id": task_id,
                             "purpose": "remote-research"})


def open_route(context, policy):
    """Read protected credentials after the caller's authenticated native claim."""
    try:
        reference = policy.research_route
        lane = policy.lane
        if (type(reference) is not ResearchReference or reference.task_id != lane.task_id
                or context["task_id"] != lane.task_id
                or context["profile"] != lane.research_profile):
            raise ValueError("Foreign Research route")
        raw = read_private_record(reference.root, route_key(reference.task_id), max_bytes=16384)
        if sha256(raw).hexdigest() != reference.credential_sha256:
            raise ValueError("Protected Research route changed")
        row = exact_object(strict_json(raw), ("schema", "task_id", "model", "link"),
                           "Research credential record")
        if (row["schema"], row["task_id"]) != (SCHEMA, lane.task_id):
            raise ValueError("Research route identity differs")
        config = AdapterConfig(**exact_object(row["model"], AdapterConfig.__dataclass_fields__,
                                               "Research model"))
        if config.context < 65536:
            raise ValueError("Research requires 64K context")
        # The protected lane cannot promise a larger request or response
        # than its exact remote executor can accept. Check before capture
        # as well as inference so an incompatible lane cannot freeze evidence.
        for name, limit in (("max_context_bytes", config.max_prompt_bytes),
                            ("max_result_bytes", config.max_response_bytes)):
            budget = getattr(policy, name)
            if type(budget) is not int or not 1 <= budget <= limit:
                raise ValueError("Native Research budget exceeds remote contract: "+name)
        protected = (reference.policy_root, policy.archive_root,
                     reference.policy_root.parent/".penny-reviewer")
        link = parse_link(row["link"], workspace=lane.workspace, protected_paths=protected)
        if not all(Path(p).is_relative_to(reference.root)
                   for p in (link.identity, link.known_hosts)):
            raise ValueError("Research credentials must remain in their dedicated root")
        # Only the prepared model-visible text crosses hosts. No credentials,
        # conversation tool history, QC signing key or task transition authority.
        transport = partial(send, link, workspace=lane.workspace, protected_paths=protected)
        return config, transport
    except Exception as exc:
        logger.warning("Native Research route refused (%s)", type(exc).__name__)
        raise


def execute_turn(context, policy, turn, prompt):
    """Read the route only after prepare_turn authenticated the native claim."""
    try:
        if turn.role != "research" or policy.source_review is None:
            raise ValueError("Research inference requires reviewed source input")
        config, transport = open_route(context, policy)
        return exchange(config, prompt, max_result_bytes=policy.max_result_bytes,
                        send=transport).content
    except Exception as exc:
        logger.warning("Native Research inference refused (%s)", type(exc).__name__)
        raise


def capture_remote(context, policy, source_id, url, *, clock):
    """Called only by resolve_capture after its authenticated initial claim."""
    try:
        if policy.capture_plan is None or (source_id, url) not in policy.capture_plan.sources:
            raise ValueError("Source not approved by native capture plan")
        _, transport = open_route(context, policy)
        snapshot, media, body = retrieve(source_id, url, send=transport)
        if not 0 <= int(clock())-snapshot["captured_at"] <= policy.capture_plan.max_source_age:
            raise ValueError("Remote source capture stale or future")
        return snapshot, media, body
    except Exception as exc:
        logger.warning("Native Research acquisition refused (%s)", type(exc).__name__)
        raise
