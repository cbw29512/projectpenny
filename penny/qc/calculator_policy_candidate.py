"""Prepare the existing calculator's native production policy without release.

All deployment paths, criteria, model configuration and commissioning proof
must be independently supplied by the owner. No guessed workspace, invented
evidence or replacement of the existing artifact.
"""
from dataclasses import asdict
from hashlib import sha256
import logging

from .adapter_config import AdapterConfig
from .bound_runtime_policy import validate_policy
from .common import ValidationLimits, canonical_bytes, exact_object
from .browser_ssh import MAX_HTML
from .archived_browser_comparison import CHECK_MODES

logger = logging.getLogger(__name__)
TASK = "t_195fa06f"
PATH = "index.html"


def prepare_candidate(*, deployment, contract, raw_html, credential, commissioning,
                      policy_root):
    """Build a held candidate with an exact immutable artifact readback digest."""
    try:
        exact_object(deployment, ("db", "workspace", "archive_root", "log_root",
            "receipt_root", "good_root", "limits", "model", "principal"),
            "calculator deployment")
        exact_object(contract, ("contract_id", "contract_version", "criteria",
            "semantic_map", "execution_map"), "owner calculator contract")
        exact_object(credential, ("schema", "task_id", "link"), "calculator credential")
        if (credential["schema"] != "penny.browser-reviewer/v1"
                or credential["task_id"] != TASK):
            raise ValueError("Foreign calculator credential")
        credential_raw = canonical_bytes(credential)
        fingerprint = sha256(credential_raw).hexdigest()
        limits = ValidationLimits(**deployment["limits"])
        model = AdapterConfig(**deployment["model"])
        if type(raw_html) is not bytes or not 0 < len(raw_html) <= min(
                MAX_HTML, limits.max_file_bytes, limits.max_total_bytes):
            raise ValueError("Existing calculator artifact exceeds approved bounds")
        raw_html.decode("utf-8", errors="strict")
        row = {"schema": "penny.native-web-policy/v2", "board": "penny-business",
            "task_id": TASK, "db": deployment["db"],
            "submission": {"board": "penny-business", "producer_profile": "penny",
                "reviewer_profile": "qc", "workspace": deployment["workspace"],
                "archive_root": deployment["archive_root"], "approved_paths": [PATH],
                "contract_id": contract["contract_id"],
                "contract_version": contract["contract_version"],
                "criteria": contract["criteria"]},
            "review": {"board": "penny-business", "reviewer_profile": "qc",
                "worker_id": "qc", "correction_limit": 1, "good_workspace": None},
            "limits": asdict(limits),
            "review_policy": {"required_check_ids": sorted(CHECK_MODES),
                "semantic_map": contract["semantic_map"],
                "execution_map": contract["execution_map"],
                "model": asdict(model), "principal": deployment["principal"]},
            "reference": {"schema": "penny.profit-web-reference/v1", "path": PATH},
            "artifact_kinds": {PATH: "build-output"},
            "log_root": deployment["log_root"], "receipt_root": deployment["receipt_root"],
            "good_root": deployment["good_root"], "browser": {"credential_sha256": fingerprint},
            "commissioning": commissioning}
        validate_policy(row, TASK, root=policy_root)
        policy_raw = canonical_bytes(row)
        return policy_raw, credential_raw, {
            "task_id": TASK, "artifact_sha256": sha256(raw_html).hexdigest(),
            "policy_sha256": sha256(policy_raw).hexdigest(),
            "credential_sha256": fingerprint,
            "production_authorized": False}
    except Exception as exc:
        logger.warning("Calculator policy candidate refused (%s)", type(exc).__name__)
        raise
