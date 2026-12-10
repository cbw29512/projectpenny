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


def execute_turn(context, policy, turn, prompt):
    """Read the route only after prepare_turn authenticated the native claim."""
    try:
        reference = policy.research_route
        lane = policy.lane
        if (type(reference) is not ResearchReference or turn.role != "research"
                or reference.task_id != lane.task_id
                or context["task_id"] != lane.task_id
                or context["profile"] != lane.research_profile
                or policy.source_review is None):
            raise ValueError("Foreign Research route or missing reviewed source")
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
        protected = (reference.policy_root, policy.archive_root,
                     reference.policy_root.parent/".penny-reviewer")
        link = parse_link(row["link"], workspace=lane.workspace, protected_paths=protected)
        if not all(Path(p).is_relative_to(reference.root)
                   for p in (link.identity, link.known_hosts)):
            raise ValueError("Research credentials must remain in their dedicated root")
        # Only the prepared model-visible text crosses hosts. No credentials,
        # conversation tool history, QC signing key or task transition authority.
        transport = partial(send, link, workspace=lane.workspace, protected_paths=protected)
        return exchange(config, prompt, max_result_bytes=policy.max_result_bytes,
                        send=transport).content
    except Exception as exc:
        logger.warning("Native Research route refused (%s)", type(exc).__name__)
        raise
