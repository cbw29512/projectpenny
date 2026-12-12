"""Independent physical browser observations for an exact calculator package.

No native receipt or production authorization follows from this diagnostic.
The caller supplies the authenticated, revision-bound browser transport.
"""
from hashlib import sha256
import logging

from .common import canonical_bytes, digest
from .profit_browser_cases import compare_observations, specifications
from .browser_layout_comparison import compare_layout

logger = logging.getLogger(__name__)


def inspect_browser_package(raw, *, runner, revision, browser, persist):
    """Execute both modes; persist exact observations before returning outcomes."""
    try:
        if type(raw) is not bytes or not raw:
            raise ValueError("Exact existing HTML required")
        digest(revision, "approved browser runtime", lengths=(40,))
        identity=sha256(raw).hexdigest()
        reports={}
        for mode in ("functional","layout"):
            trial=runner(raw,mode=mode)
            if (trial.get("browser")!=browser or trial.get("runtime_revision")!=revision
                    or trial.get("artifact_sha256")!=identity or trial.get("mode")!=mode
                    or trial.get("schema")!="penny.profit-browser-trial/v1"
                    or trial.get("physical_browser_trial") is not True
                    or trial.get("network_namespace_verified") is not True
                    or any(trial.get(key) is not False for key in
                        ("native_review_receipt","product_accepted","untrusted_product_isolation_verified"))):
                raise ValueError("Unexpected physical browser identity or scope")
            comparison=(compare_observations(trial["observations"]) if mode=="functional"
                        else compare_layout(trial["observations"],specifications()[0]))
            if canonical_bytes(comparison)!=canonical_bytes(trial["comparison"]):
                raise ValueError("Independent browser comparison differs")
            evidence=canonical_bytes(trial)
            persist(mode,evidence,comparison)
            reports[mode]={"status":comparison["status"],
                           "evidence_sha256":sha256(evidence).hexdigest()}
        return reports
    except Exception as exc:
        logger.warning("Calculator browser package inspection stopped (%s)",type(exc).__name__)
        raise
