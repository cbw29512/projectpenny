"""Replay owner-authored physical controls through the dedicated browser route.

Diagnostic only: no product, task state, policy, or acceptance changes.
Capture exact request/reply bytes in a new private evidence directory.
"""
import argparse
import base64
import hashlib
import json
import logging
import os
from pathlib import Path
import subprocess
import tempfile

logger = logging.getLogger(__name__)
CASES = (
    "standard", "per_order", "zero_revenue", "negative_profit",
    "fractional", "invalid_orders", "invalid_percent", "invalid_units",
)
CONTROLS = (
    ("layout-positive", "penny-chrome-test.DkWyOL10/request.json", "layout", "passed"),
    ("layout-negative", "penny-qc-negative.GH1re31J/request.json", "layout", "failed"),
    ("functional-positive", "penny-functional-6ei7xy4w/positive-request.json", "functional", "passed"),
    ("functional-negative", "penny-functional-6ei7xy4w/negative-request.json", "functional", "failed"),
)


def check_result(result, request, mode, expected):
    """Validate exact response identity and expected diagnostic outcome."""
    if (result.get("schema") != "penny.profit-browser-trial/v1"
            or result.get("artifact_sha256") != request["artifact_sha256"]
            or result.get("mode") != mode
            or result.get("physical_browser_trial") is not True
            or result.get("network_namespace_verified") is not True
            or any(result.get(k) is not False for k in (
                "native_review_receipt", "product_accepted",
                "untrusted_product_isolation_verified"))):
        raise ValueError("Unexpected physical response identity or scope")
    comparison = result["comparison"]
    if comparison["status"] != expected:
        raise ValueError("Physical control classification differs")
    if mode == "functional":
        rows = comparison["cases"]
        if tuple(r["case"] for r in rows) != CASES or any(
                r["status"] != expected for r in rows):
            raise ValueError("Functional case results differ")
    else:
        rows = comparison["viewports"]
        if tuple(r["viewport"]["width"] for r in rows) != (360, 1280):
            raise ValueError("Layout viewport results differ")
        if any(r["status"] != expected for r in rows):
            raise ValueError("Layout case results differ")
        if expected == "failed" and not all(any(
                f["code"] == "horizontal-overflow" for f in r["findings"]) for r in rows):
            raise ValueError("Seeded layout defect not detected")
    return len(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    try:
        os.umask(0o077)
        home = Path.home()
        root = Path(tempfile.mkdtemp(prefix="penny-containment-replay-", dir=home))
        print("Evidence directory:", root, flush=True)
        key = home / ".penny-browser-link/identity"
        pin = home / ".penny-browser-link/known_hosts"
        cmd = ["/usr/bin/ssh", "-T", "-F", "/dev/null", "-i", str(key),
               "-o", "BatchMode=yes", "-o", "IdentitiesOnly=yes",
               "-o", "IdentityAgent=none", "-o", "StrictHostKeyChecking=yes",
               "-o", "UserKnownHostsFile="+str(pin),
               "-o", "GlobalKnownHostsFile=/dev/null",
               "-o", "HostKeyAlgorithms=ssh-ed25519",
               "-o", "ClearAllForwardings=yes", "-o", "ForwardAgent=no",
               "-o", "ForwardX11=no", "-o", "UpdateHostKeys=no",
               "-o", "PermitLocalCommand=no", "-o", "ConnectTimeout=5",
               "-o", "ConnectionAttempts=1", "penny-browser-link@192.168.50.50"]
        # A forbidden command must never execute, even with the correct key.
        denied = subprocess.run(cmd + ["penny-invalid-diagnostic"],
                                input=b"", capture_output=True, timeout=20)
        (root / "command-denied.stderr").write_bytes(denied.stderr)
        if denied.returncode != 126 or denied.stdout:
            raise ValueError("Unexpected forced-command refusal")
        print("Unauthorized command: refused", flush=True)
        for name, rel, mode, expected in CONTROLS:
            payload = (home / rel).read_bytes()
            if len(payload) > 351000:
                raise ValueError("Fixture exceeds request bound")
            request = json.loads(payload)
            raw = base64.b64decode(request["html"], validate=True)
            if (request["schema"] != "penny.browser-exchange/v1"
                    or request["mode"] != mode
                    or hashlib.sha256(raw).hexdigest() != request["artifact_sha256"]):
                raise ValueError("Stored fixture identity differs")
            (root / (name + ".request.json")).write_bytes(payload)
            reply = subprocess.run(cmd + ["penny-browser-exchange-v1"],
                                   input=payload, capture_output=True, timeout=210)
            (root / (name + ".stderr")).write_bytes(reply.stderr)
            (root / (name + ".result.json")).write_bytes(reply.stdout)
            if reply.returncode:
                print(reply.stderr.decode(errors="replace")[-6000:], flush=True)
                raise RuntimeError(name + " execution failed")
            count = check_result(json.loads(reply.stdout), request, mode, expected)
            print(f"{name}: {count} cases correctly classified", flush=True)
        print("PHYSICAL CONTROL REPLAY PASSED; not production commissioning", flush=True)
        return 0
    except Exception:
        logger.exception("Physical control replay stopped")
        return 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
