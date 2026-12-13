"""Validate the exact private evidence bundle before provisioning.

Hash matching verifies integrity, not truth or independent execution.
"""
from hashlib import sha256
import logging
from pathlib import Path

from .activation_gate import EVIDENCE_KEYS, bounded, validate_activation
from .ollama_transport import strict_json
from .proxy_main import load_settings

logger = logging.getLogger(__name__)


def validate_bundle(directory, config_path, token_path, runtime_root):
    try:
        directory = Path(directory)
        raw = bounded(config_path, 16384)
        port, protocol, _ = load_settings(config_path, token_path,
                                          inspection_enabled=False)
        if port != 18883 or bounded(config_path, 16384) != raw:
            raise ValueError("Invalid staged settings")
        record = strict_json(bounded(directory / "activation.json", 16384))
        approval = validate_activation(record, config_bytes=raw,
            config=protocol.state.adapter.config,
            report_path=directory / "semantic-report.jsonl", runtime_root=runtime_root)
        # Require actual reviewed evidence bytes, not merely four digest strings.
        for name in EVIDENCE_KEYS:
            evidence = bounded(directory / (name + ".json"), 1024 * 1024)
            if sha256(evidence).hexdigest() != record["evidence"][name]:
                raise ValueError("Independent evidence digest mismatch")
        return approval
    except Exception as exc:
        logger.warning("QC activation bundle rejected (%s)", type(exc).__name__)
        raise
