"""Require every QC finding to cite a matching semantic or execution record."""
import json
import logging

from .common import canonical_bytes, text
from .execution_evidence import check_reference
from .semantic_evidence import observation_reference

logger = logging.getLogger(__name__)


def verify_finding_evidence(result, observations, execution_records):
    """Reject unsupported findings and findings inconsistent with their evidence."""
    try:
        result = json.loads(canonical_bytes(result))
        observations = json.loads(canonical_bytes(observations))
        execution_records = json.loads(canonical_bytes(execution_records))
        semantic = {observation_reference(row): row for row in observations}
        deterministic = {check_reference(row): row for row in execution_records}
        for finding in result["findings"]:
            ref = text(finding["evidence_ref"], "finding evidence reference", 1000)
            severity = finding["severity"]
            if ref in semantic:
                record = semantic[ref]
                observation = record["observation"]
                if (finding["criterion_id"] != record["criterion_id"]
                        or finding["artifact"] != record["artifact_path"]):
                    raise ValueError("Finding does not match cited semantic observation")
                line = observation["line"]
                expected_location = str(line) if line is not None else None
                if finding["location"] != expected_location:
                    raise ValueError("Finding location differs from cited semantic evidence")
                if ((observation["status"] == "violated") == (severity == "info")):
                    raise ValueError("Finding severity contradicts semantic evidence")
            elif ref in deterministic:
                record = deterministic[ref]
                if (finding["criterion_id"] is not None or finding["artifact"] is not None
                        or finding["location"] is not None):
                    raise ValueError("Execution finding cannot claim source location")
                if ((record["status"] == "failed") == (severity == "info")):
                    raise ValueError("Finding severity contradicts execution evidence")
            else:
                raise ValueError("Finding references untrusted or missing evidence")
        return True
    except Exception as exc:
        logger.warning("QC finding evidence rejected (%s)", type(exc).__name__)
        raise
