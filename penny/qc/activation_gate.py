"""Production inspection authorization for the trusted systemd service.

The manager supplies root-provisioned credentials; a report alone grants no
authority. External evidence references require independent owner review.
"""
from hashlib import sha256
import logging
from pathlib import Path

from .common import canonical_sha256, digest, exact_object, text
from .ollama_transport import strict_json
from .semantic_report import verify_report
from .semantic_exam_suites import SUITES

logger = logging.getLogger(__name__)
MODULES = tuple("__init__ adapter_config common heartbeat request result ollama_transport proxy_http proxy_main proxy_protocol proxy_state semantic_adapter semantic_response activation_gate semantic_report semantic_exam semantic_exam_suites semantic_exam_cases exam_fixtures exam_runner exam_score review_error_metrics activation_bundle".split())
EVIDENCE_KEYS = ("held_lifecycle", "target_resources", "reviewer_containment",
                 "independent_model_acceptance")
SCHEMA = "penny.qc-activation/v1"


def bounded(path, limit):
    with Path(path).open("rb") as stream:
        data = stream.read(limit + 1)
    if not data or len(data) > limit:
        raise ValueError("Missing or oversized activation input")
    return data


def runtime_fingerprint(root):
    """Bind the reviewed runtime and examination implementation, not Git labels."""
    root = Path(root)
    return canonical_sha256({
        name + ".py": sha256(bounded(root / (name + ".py"), 1024 * 1024)).hexdigest()
        for name in MODULES
    })


def validate_activation(record, *, config_bytes, config, report_path, runtime_root):
    """Fail closed before listening; do not infer that referenced evidence is true."""
    try:
        exact_object(record, ("schema", "approval_id", "config_sha256",
                     "runtime_sha256", "report_sha256", "evidence"), "QC activation")
        if record["schema"] != SCHEMA:
            raise ValueError("Unexpected activation schema")
        text(record["approval_id"], "owner approval reference", 160)
        evidence = exact_object(record["evidence"], EVIDENCE_KEYS, "activation evidence")
        for name in EVIDENCE_KEYS:
            digest(evidence[name], name)
        expected = {
            "config_sha256": sha256(config_bytes).hexdigest(),
            "runtime_sha256": runtime_fingerprint(runtime_root),
        }
        for name, value in expected.items():
            if digest(record[name], name) != value:
                raise ValueError("Activation does not bind exact deployment")
        result = verify_report(report_path, config, suite=SUITES[1])
        if digest(record["report_sha256"], "semantic report") != result["report_sha256"]:
            raise ValueError("Activation does not bind exact report")
        return record["approval_id"]
    except Exception as exc:
        logger.warning("QC activation refused (%s)", type(exc).__name__)
        raise


def authorize(config_bytes, config, credential_directory):
    """Read only manager-provisioned activation and report credentials."""
    directory = Path(credential_directory)
    record = strict_json(bounded(directory / "qc-activation", 16384))
    return validate_activation(record, config_bytes=config_bytes, config=config,
                               report_path=directory / "qc-report",
                               runtime_root=Path(__file__).resolve().parent)
