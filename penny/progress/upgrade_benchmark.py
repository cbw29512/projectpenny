"""Compare independently reviewed, matched compute benchmark runs."""
import logging
import re
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class Benchmark:
    suite_sha256: str
    configuration_sha256: str
    evidence_sha256: str
    attempted: int
    correct: int
    failed: int
    elapsed_ms: int


def _validate(run):
    if type(run) is not Benchmark:
        raise ValueError("invalid benchmark")
    for digest in (run.suite_sha256,run.configuration_sha256,run.evidence_sha256):
        if type(digest) is not str or not re.fullmatch(r"[0-9a-f]{64}",digest):
            raise ValueError("invalid benchmark digest")
    if (any(type(v) is not int for v in
            (run.attempted,run.correct,run.failed,run.elapsed_ms))
            or not 1<=run.attempted<=100000
            or not 0<=run.correct<=run.attempted
            or not 0<=run.failed<=run.attempted-run.correct
            or not 1<=run.elapsed_ms<=86400000):
        raise ValueError("invalid benchmark measurements")


def compare_upgrade(before, after):
    """Report measured deltas only; neither causality nor approval is implied."""
    try:
        _validate(before)
        _validate(after)
        if (before.suite_sha256!=after.suite_sha256
                or before.attempted!=after.attempted
                or before.configuration_sha256==after.configuration_sha256
                or before.evidence_sha256==after.evidence_sha256):
            raise ValueError("distinct configurations and matched benchmark required")
        quality=after.correct-before.correct
        failures=before.failed-after.failed
        time_saved=before.elapsed_ms-after.elapsed_ms
        deltas=(quality,failures,time_saved)
        direction=("mixed" if min(deltas)<0<max(deltas) else
                   "improved" if max(deltas)>0 else
                   "regressed" if min(deltas)<0 else "unchanged")
        return dict(suite_sha256=before.suite_sha256,
                    before_evidence_sha256=before.evidence_sha256,
                    after_evidence_sha256=after.evidence_sha256,
                    before_configuration_sha256=before.configuration_sha256,
                    after_configuration_sha256=after.configuration_sha256,
                    attempted=before.attempted,correct_delta=quality,
                    failures_avoided=failures,elapsed_ms_saved=time_saved,
                    direction=direction,evidence_verified=False,
                    hardware_causality_verified=False,
                    purchase_authorized=False,authorized_cents=0)
    except Exception as exc:
        logger.error("Upgrade benchmark comparison refused (%s)",type(exc).__name__)
        raise
