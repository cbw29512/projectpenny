"""Owner-run production startup check using the existing strict QC client."""
import http.client
import json
import logging
from pathlib import Path
import sys
from time import monotonic, sleep, time
from uuid import uuid4

from qualify_held_qc_http import request

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from penny.qc.common import ValidationLimits
from penny.qc.proxy_main import load_settings, read_bounded
from penny.qc.remote_client import RemoteClient
from penny.qc.remote_transport import ProxyTransport
from penny.qc.semantic_exam import score
from penny.qc.semantic_exam_cases import cases

logger = logging.getLogger(__name__)


def check(client, token, *, call=request, deadline=45):
    """Prove readiness, authentication and one exact known-answer observation."""
    try:
        end = monotonic() + deadline
        while monotonic() < end:
            try:
                row = client.health()
                if row["status"] == "ready":
                    break
            except (OSError, http.client.HTTPException):
                pass
            sleep(0.5)
        else:
            raise RuntimeError("No fresh authenticated production heartbeat")
        wrong = "b" * 64 if token == "a" * 64 else "a" * 64
        if call(wrong, "/v1/health")[0] != 401:
            raise ValueError("Unauthorized request not rejected")
        if call(token, "/v1/inspect", b"{}")[0] != 400:
            raise ValueError("Malformed inspection not rejected")
        case = cases()[0]
        began = int(time())
        observation = client.inspect(str(uuid4()), case.criterion,
                                     case.artifact.encode("utf-8"))
        if not score(case, observation)["correct"]:
            raise ValueError("Production known-answer inspection failed")
        after = client.health()
        if (after["status"] != "ready" or after["last_success_at"] is None
                or after["last_success_at"] < began):
            raise ValueError("Missing fresh completion heartbeat")
        return {"schema": "penny.qc-production-startup/v1",
                "authenticated": True, "unauthorized_rejected": True,
                "malformed_rejected": True, "actual_inspection": True,
                "model": client.config.model, "model_digest": client.config.model_digest,
                "checked_at": after["checked_at"], "product_accepted": False}
    except Exception as exc:
        logger.warning("Production QC startup check failed (%s)", type(exc).__name__)
        raise


def main():
    try:
        config = Path("/etc/penny-qc/proxy.json")
        credential = Path("/etc/penny-qc/token")
        port, protocol, _ = load_settings(config, credential, inspection_enabled=False)
        if port != 18883:
            raise ValueError("Unexpected QC port")
        cfg = protocol.state.adapter.config
        token = read_bounded(credential, 257).decode("ascii").rstrip("\n")
        # Limits are only for this one known-answer diagnostic, not task policy.
        limits = ValidationLimits(65536, 1, 4096, 4096, 1, 1, 1, 1, 1, 4000, 256)
        transport = ProxyTransport(port=port, token=token,
            timeout=min(1200, protocol.state.max_operation_age + 5),
            max_request_bytes=protocol.max_body_bytes,
            max_response_bytes=cfg.max_response_bytes)
        client = RemoteClient(transport, cfg, limits=limits,
                              max_health_age=protocol.state.max_idle_age)
        print(json.dumps(check(client, token), sort_keys=True))
        return 0
    except Exception as exc:
        logger.error("QC production check stopped (%s)", type(exc).__name__)
        return 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
