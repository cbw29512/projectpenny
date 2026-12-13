"""Bind calculator browser observations to the exact native archived candidate.

This is a diagnostic evidence comparator, not a transport authenticator.
Only a trusted executor may supply fresh browser observations to native QC.
"""
from hashlib import sha256
import logging

from .common import exact_object, relative_path, digest, text, canonical_bytes
from .browser_layout_comparison import compare_layout
from .profit_browser_cases import specifications, compare_observations

logger=logging.getLogger(__name__)
FUNCTIONAL_CHECK="profit-browser-functional"
LAYOUT_CHECK="browser-responsive-layout"
CHECK_MODES={FUNCTIONAL_CHECK:"functional",LAYOUT_CHECK:"layout"}
MAX_HTML_BYTES=256*1024


def compare_archived_trial(request, artifacts, *, path, check_id, trial, limits):
    """Recompute diagnostic evidence against the native manifest and bytes.

    No approval or proof of host isolation follows from this pure comparison.
    The installed executor must authenticate execution before using this result.
    """
    try:
        path=relative_path(path,limits)
        if check_id not in CHECK_MODES:
            raise ValueError("Unrecognized browser check")
        mode=CHECK_MODES[check_id]
        if type(artifacts) is not dict or path not in artifacts:
            raise ValueError("Archived browser candidate missing")
        raw=artifacts[path]
        if (type(raw) is not bytes or not 0<len(raw)<=min(MAX_HTML_BYTES,limits.max_file_bytes)
                or not path.lower().endswith(".html")):
            raise ValueError("Invalid archived HTML candidate")
        entries=[r for r in request["artifacts"] if r["relative_path"]==path]
        expected=sha256(raw).hexdigest()
        if (len(entries)!=1 or entries[0]["sha256"]!=expected
                or entries[0]["size_bytes"]!=len(raw)):
            raise ValueError("Browser candidate differs from native manifest")
        exact_object(trial,("schema","browser","artifact_sha256","network_namespace_verified",
            "mode","observations","comparison","physical_browser_trial","native_review_receipt",
            "untrusted_product_isolation_verified","product_accepted")
            + (("runtime_revision",) if isinstance(trial,dict) and "runtime_revision" in trial else ()),
            "browser diagnostic report")
        if "runtime_revision" in trial:
            digest(trial["runtime_revision"],"browser runtime revision",lengths=(40,))
        if (trial["schema"]!="penny.profit-browser-trial/v1"
                or digest(trial["artifact_sha256"],"browser artifact digest")!=expected
                or trial["mode"]!=mode or trial["network_namespace_verified"] is not True
                or trial["physical_browser_trial"] is not True
                or any(trial[k] is not False for k in ("native_review_receipt",
                    "untrusted_product_isolation_verified","product_accepted"))):
            raise ValueError("Browser diagnostic identity or scope mismatch")
        text(trial["browser"],"browser version",min(200,limits.max_text_chars))
        if len(canonical_bytes(trial))>limits.max_payload_bytes:
            raise ValueError("Browser diagnostic exceeds approved bound")
        comparison=(compare_layout(trial["observations"],specifications()[0])
                    if mode=="layout" else compare_observations(trial["observations"]))
        if canonical_bytes(comparison)!=canonical_bytes(trial["comparison"]):
            raise ValueError("Browser comparison differs from independent replay")
        return {"schema":"penny.archived-browser-comparison/v1","check_id":check_id,
                "artifact_path":path,"artifact_sha256":expected,
                "manifest_sha256":digest(request["submission"]["manifest_sha256"],"manifest digest"),
                "review_id":request["review_id"],"status":comparison["status"],
                "comparison":comparison,"execution_authenticated":False,
                "product_accepted":False}
    except Exception:
        logger.exception("Archived browser evidence refused")
        raise
