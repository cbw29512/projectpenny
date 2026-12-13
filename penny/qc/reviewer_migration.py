"""Prepare a reference-only remote policy using existing native validation."""
from hashlib import sha256
import logging
from pathlib import Path

from .bound_remote_review import parse_remote
from .bound_runtime_policy import validate_policy
from .common import canonical_bytes, canonical_sha256
from .ollama_transport import strict_json
from .private_record import persist_private_record, read_private_record
from .reviewer_credentials import read_reviewer, reviewer_key

logger = logging.getLogger(__name__)
REMOTE_SCHEMAS = frozenset(("penny.native-remote-policy/v1",
    "penny.native-remote-text-policy/v1", "penny.native-remote-text-policy/v2"))


def prepare(task_id, raw, *, root):
    """Return validated replacement and private record, without changing files."""
    try:
        row = strict_json(raw)
        if (type(row) is not dict or row.get("schema") not in REMOTE_SCHEMAS
                or row.get("board") != "penny-business" or row.get("task_id") != task_id):
            raise ValueError("Not the requested remote business policy")
        remote = row["remote"]
        if type(remote) is dict and set(remote) == {"credential_sha256"}:
            policy = validate_policy(row, task_id, root=root)
            parse_remote(read_reviewer(policy.remote), workspace=policy.submission.workspace)
            return raw, None, policy.remote
        parse_remote(remote, workspace=row["submission"]["workspace"])
        record = canonical_bytes({"schema": "penny.remote-reviewer/v1",
                                  "task_id": task_id, "remote": remote})
        candidate = dict(row, remote={"credential_sha256": sha256(record).hexdigest()})
        policy = validate_policy(candidate, task_id, root=root)
        return canonical_bytes(candidate), record, policy.remote
    except Exception as exc:
        logger.warning("Remote policy migration refused (%s)", type(exc).__name__)
        raise


def migrate(task_id, *, root, replace):
    """Caller owns a stopped gateway and exclusive maintenance window.

    The credential is persisted first. A failed policy replacement leaves an
    immutable matching credential for safe retry, not a broken reference.
    """
    try:
        root = Path(root)
        key = canonical_sha256({"board": "penny-business", "task_id": task_id})
        raw = read_private_record(root, key, max_bytes=8*1024*1024)
        desired, record, ref = prepare(task_id, raw, root=root)
        if record is None:
            return "already-migrated"
        # The owner creates the private sibling root; never invent paths.
        persist_private_record(ref.root, reviewer_key(task_id), record)
        parse_remote(read_reviewer(ref), workspace=str(
            strict_json(desired)["submission"]["workspace"]))
        if read_private_record(root, key, max_bytes=8*1024*1024) != raw:
            raise ValueError("Policy changed during migration")
        replace(root / (key + ".json"), desired, 0o600)
        if read_private_record(root, key, max_bytes=8*1024*1024) != desired:
            raise RuntimeError("Migrated policy verification failed")
        return "migrated"
    except Exception as exc:
        logger.warning("Remote policy migration stopped (%s)", type(exc).__name__)
        raise
