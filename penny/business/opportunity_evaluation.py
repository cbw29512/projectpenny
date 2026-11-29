"""Advisory opportunity evaluation: evidence coverage, not predicted profit."""
import logging
import re
from dataclasses import dataclass
from enum import Enum

logger = logging.getLogger(__name__)


class Criterion(Enum):
    DEMAND = "customer_demand"
    COMPETITION = "competitor_evidence"
    DIFFERENTIATION = "differentiation"
    COST = "production_cost"
    FEASIBILITY = "resource_feasibility"
    REVENUE = "revenue_model"
    TEST = "measurable_test"


class Finding(Enum):
    SUPPORTED = "supported"
    CONTRADICTED = "contradicted"
    UNKNOWN = "unknown"


@dataclass(frozen=True, slots=True)
class Observation:
    criterion: Criterion
    finding: Finding
    evidence_sha256: str | None = None


def evaluate(observations):
    """Summarize caller-reviewed findings; never certify supplied evidence.

    A digest identifies evidence but cannot establish its truth or relevance.
    Missing findings stay unknown, rather than receiving an invented score.
    """
    try:
        if type(observations) is not tuple or len(observations) > len(Criterion):
            raise ValueError("invalid observation count")
        by_criterion = {}
        for obs in observations:
            if (type(obs) is not Observation or type(obs.criterion) is not Criterion
                    or type(obs.finding) is not Finding or obs.criterion in by_criterion):
                raise ValueError("invalid or duplicate observation")
            if obs.finding is Finding.UNKNOWN:
                if obs.evidence_sha256 is not None:
                    raise ValueError("unknown finding cannot assert evidence")
            elif (type(obs.evidence_sha256) is not str
                    or not re.fullmatch(r"[0-9a-f]{64}", obs.evidence_sha256)):
                raise ValueError("finding requires an evidence digest")
            by_criterion[obs.criterion] = obs.finding
        findings = {c.value: by_criterion.get(c, Finding.UNKNOWN).value for c in Criterion}
        gaps = [k for k,v in findings.items() if v == Finding.UNKNOWN.value]
        conflicts = [k for k,v in findings.items() if v == Finding.CONTRADICTED.value]
        return {
            "findings": findings,
            "research_gaps": gaps,
            "contradictions": conflicts,
            "next_step": ("resolve_contradictions" if conflicts else
                          "collect_evidence" if gaps else "independent_review"),
            "evidence_verified": False,
            "experiment_authorized": False,
            "commercial_release_authorized": False,
        }
    except Exception as exc:
        logger.error("Opportunity evaluation refused (%s)", type(exc).__name__)
        raise
