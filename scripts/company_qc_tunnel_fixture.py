"""Synthetic transport-only fixture for the real QC proxy/client, never Ollama."""
import json
from hashlib import sha256
import logging
from uuid import uuid4

from penny.qc.adapter_config import AdapterConfig
from penny.qc.common import ValidationLimits
from penny.qc.proxy_http import ProxyServer
from penny.qc.proxy_protocol import ProxyProtocol
from penny.qc.proxy_state import ProxyState
from penny.qc.remote_client import RemoteClient
from penny.qc.remote_transport import ProxyTransport
from penny.qc.semantic_adapter import SemanticAdapter

logger = logging.getLogger(__name__)
CFG = AdapterConfig("synthetic-transport-only", "a"*64, 8192, None,
                    16384, 1024, 65536, 10)
LIMITS = ValidationLimits(65536, 1, 16384, 16384, 1, 1, 1, 1, 1, 2000, 256)
CRITERION = "Return the exact synthetic source line for transport qualification."


def build_server(token, artifact, *, port=0):
    calls = []

    def fake_ollama(path, payload=None, **kwargs):
        if path == "/api/ps":
            return {"models":[{"name":CFG.model,"digest":CFG.model_digest,
                               "context_length":CFG.context}]}
        if path != "/api/chat":
            raise ValueError("Unexpected fixture route")
        content = json.loads(payload["messages"][1]["content"])
        if content != {"criterion":CRITERION,
                       "lines":[{"line":1,"text":artifact.decode("ascii")}]}:
            raise ValueError("Unexpected synthetic artifact")
        calls.append(path)
        return {"model":CFG.model,"done":True,"done_reason":"stop",
            "prompt_eval_count":10,"eval_count":10,
            "message":{"role":"assistant","content":json.dumps({
                "status":"satisfied","line":1,"quote":artifact.decode("ascii"),
                "reason":"Synthetic transport fixture only"})}}

    state = ProxyState(SemanticAdapter(CFG,fake_ollama),
                       max_idle_age=120,max_operation_age=30)
    if not state.probe():
        raise RuntimeError("Synthetic proxy probe failed")
    protocol = ProxyProtocol(state,token=token,max_body_bytes=65536)
    return ProxyServer(port,protocol), calls


def inspect_client(port, token, artifact, *, config=CFG, criterion=CRITERION):
    """Use the real client, exact source validation and a negative auth check."""
    try:
        def transport(secret):
            return ProxyTransport(port=port,token=secret,timeout=config.timeout_seconds+5,
                max_request_bytes=65536,max_response_bytes=65536)

        wrong = "x"*64 if token != "x"*64 else "y"*64
        try:
            transport(wrong).request("/v1/health")
        except RuntimeError as exc:
            if str(exc) != "QC proxy returned HTTP 401":
                raise
        else:
            raise RuntimeError("Invalid credential was accepted")
        client = RemoteClient(transport(token),config,limits=LIMITS,max_health_age=90)
        observation = client.inspect(str(uuid4()),criterion,artifact)
        if (observation["observation"]["status"] != "satisfied"
                or observation["observation"]["quote"].encode("ascii") != artifact):
            raise ValueError("Synthetic source evidence mismatch")
        return {"schema":"penny.qc-tunnel-fixture/v1",
                "artifact_sha256":sha256(artifact).hexdigest(),
                "unauthorized_rejected":True,"synthetic":True,
                "production_authorized":False}
    except Exception as exc:
        logger.warning("QC tunnel fixture refused (%s)",type(exc).__name__)
        raise
