"""Independently replay the four archived owner browser diagnostic controls.

This verifies recorded observations and binds exact evidence bytes. It cannot
authenticate their origin or prove producer/reviewer isolation. Never use the
result alone as permission to admit a web production task.
"""
import base64
from hashlib import sha256
import logging
from pathlib import Path

from .browser_layout_comparison import compare_layout
from .browser_ssh import MAX_HTML, MAX_REPLY
from .browser_target import MAX_REQUEST
from .common import canonical_bytes, digest, exact_object, text
from .containment_audit import read_bounded
from .ollama_transport import strict_json
from .profit_browser_cases import compare_observations, specifications

logger = logging.getLogger(__name__)
CONTROLS = (
    ("layout-positive", "layout", "passed"),
    ("layout-negative", "layout", "failed"),
    ("functional-positive", "functional", "passed"),
    ("functional-negative", "functional", "failed"),
)


def verify_control(request_raw, result_raw, *, mode, expected):
    """Check exact transport identity, then recompute the recorded verdict."""
    try:
        if mode not in ("layout", "functional") or expected not in ("passed", "failed"):
            raise ValueError("Unsupported diagnostic control")
        if not 0 < len(request_raw) <= MAX_REQUEST or not 0 < len(result_raw) <= MAX_REPLY:
            raise ValueError("Diagnostic evidence exceeds transport bounds")
        request = exact_object(strict_json(request_raw),
            ("schema", "mode", "artifact_sha256", "html"), "diagnostic request")
        result = exact_object(strict_json(result_raw),
            ("schema", "browser", "artifact_sha256", "network_namespace_verified",
             "mode", "observations", "comparison", "physical_browser_trial",
             "native_review_receipt", "untrusted_product_isolation_verified",
             "product_accepted"), "diagnostic result")
        if canonical_bytes(request) != request_raw or canonical_bytes(result) != result_raw:
            raise ValueError("Noncanonical diagnostic evidence")
        raw = base64.b64decode(request["html"], validate=True)
        identity = sha256(raw).hexdigest()
        if (not 0 < len(raw) <= MAX_HTML
                or base64.b64encode(raw).decode("ascii") != request["html"]
                or request["schema"] != "penny.browser-exchange/v1"
                or result["schema"] != "penny.profit-browser-trial/v1"
                or request["mode"] != mode or result["mode"] != mode
                or request["artifact_sha256"] != identity
                or result["artifact_sha256"] != identity
                or result["physical_browser_trial"] is not True
                or result["network_namespace_verified"] is not True
                or any(result[k] is not False for k in (
                    "native_review_receipt", "untrusted_product_isolation_verified",
                    "product_accepted"))):
            raise ValueError("Diagnostic identity or scope differs")
        version = text(result["browser"], "browser version", 200)
        comparison = (compare_layout(result["observations"], specifications()[0])
                      if mode == "layout" else compare_observations(result["observations"]))
        if (canonical_bytes(comparison) != canonical_bytes(result["comparison"])
                or comparison["status"] != expected):
            raise ValueError("Diagnostic verdict differs from independent comparison")
        rows = comparison["viewports" if mode == "layout" else "cases"]
        if any(row["status"] != expected for row in rows):
            raise ValueError("Not every control case was correctly classified")
        if mode == "layout" and expected == "failed" and not all(
                any(f["code"] == "horizontal-overflow" for f in row["findings"]) for row in rows):
            raise ValueError("Seeded layout defect not observed")
        return {"artifact_sha256": identity, "browser": version, "cases": len(rows),
                "status": expected, "request_sha256": sha256(request_raw).hexdigest(),
                "result_sha256": sha256(result_raw).hexdigest()}
    except Exception as exc:
        logger.warning("Browser evidence replay refused (%s)", type(exc).__name__)
        raise


def verify_replay(root, *, runtime_revision):
    """Digest-bound diagnostic report, explicitly not commissioning."""
    try:
        root = Path(root)
        digest(runtime_revision, "owner-reported runtime revision", lengths=(40,))
        if not root.is_absolute() or root.resolve(strict=True) != root or not root.is_dir():
            raise ValueError("Canonical evidence directory required")
        controls = {}
        for name, mode, expected in CONTROLS:
            controls[name] = verify_control(
                read_bounded(root / (name + ".request.json"), MAX_REQUEST),
                read_bounded(root / (name + ".result.json"), MAX_REPLY),
                mode=mode, expected=expected)
        if len({r["browser"] for r in controls.values()}) != 1:
            raise ValueError("Browser version changed during replay")
        for mode in ("layout", "functional"):
            if controls[mode + "-positive"]["artifact_sha256"] == controls[mode + "-negative"]["artifact_sha256"]:
                raise ValueError("Positive and negative fixtures must differ")
        return {"schema": "penny.browser-diagnostic-replay/v1",
                "owner_reported_runtime_revision": runtime_revision,
                "controls": controls, "cases": sum(r["cases"] for r in controls.values()),
                "recorded_observations_verified": True, "origin_authenticated": False,
                "reviewer_isolation_verified": False, "production_authorized": False}
    except Exception as exc:
        logger.warning("Browser replay evidence refused (%s)", type(exc).__name__)
        raise
