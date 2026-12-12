"""Existing remote semantic reviewer credential staging for held policies."""
from hashlib import sha256
import logging
import os

logger = logging.getLogger(__name__)


def prepare_remote_credential(policy, stage, *, check_disjoint):
    """Preserve the existing exact digest and no-write staging boundary."""
    try:
        from penny.qc.reviewer_credentials import read_reviewer, reviewer_key, ReviewerReference
        from penny.qc.bound_remote_review import parse_remote
        from penny.qc.private_record import open_private_root, read_private_record
        check_disjoint(stage, policy.remote.root)
        os.close(open_private_root(policy.remote.root))
        credential = None
        try:
            remote = read_reviewer(policy.remote)
        except FileNotFoundError:
            staged = ReviewerReference(policy.remote.task_id,
                                       policy.remote.credential_sha256, stage)
            remote = read_reviewer(staged)
            credential = read_private_record(stage, reviewer_key(policy.remote.task_id),
                                             max_bytes=16384)
            if sha256(credential).hexdigest() != policy.remote.credential_sha256:
                raise ValueError("Staged reviewer credential changed")
        parse_remote(remote, workspace=policy.submission.workspace)
        return credential
    except Exception as exc:
        logger.warning("Held remote credential preparation refused (%s)", type(exc).__name__)
        raise


def publish_remote_credential(policy, credential):
    """Caller owns the stopped-gateway maintenance window."""
    try:
        from penny.qc.reviewer_credentials import read_reviewer, reviewer_key
        from penny.qc.bound_remote_review import parse_remote
        from penny.qc.private_record import persist_private_record
        if credential is not None:
            if sha256(credential).hexdigest() != policy.remote.credential_sha256:
                raise ValueError("Staged reviewer credential changed")
            persist_private_record(policy.remote.root, reviewer_key(policy.remote.task_id), credential)
        parse_remote(read_reviewer(policy.remote), workspace=policy.submission.workspace)
    except Exception as exc:
        logger.warning("Held remote credential publication refused (%s)", type(exc).__name__)
        raise
