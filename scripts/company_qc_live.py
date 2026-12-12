"""Explicit resident-model smoke using the already qualified QC transport."""
from dataclasses import asdict
import logging

from penny.qc.adapter_config import AdapterConfig
from penny.qc.ollama_transport import local_request
from penny.qc.proxy_http import ProxyServer
from penny.qc.proxy_protocol import ProxyProtocol
from penny.qc.proxy_state import ProxyState
from penny.qc.semantic_adapter import SemanticAdapter

logger = logging.getLogger(__name__)
CRITERION = "The release note describes the export feature."


def resident_config(model, *, transport=local_request):
    """Diagnostic fingerprint from actual residency, never a production approval."""
    try:
        rows = transport("/api/ps", timeout=5, max_response_bytes=65536)["models"]
        # Never load a model, evict another model, or select an implicit fallback.
        if len(rows) != 1 or rows[0]["name"] != model:
            raise ValueError("Exactly the explicitly selected model must be resident")
        row = rows[0]
        return AdapterConfig(model,row["digest"],row["context_length"],False,
                             16384,1024,65536,120)
    except Exception as exc:
        logger.warning("Resident QC candidate unavailable (%s)",type(exc).__name__)
        raise


def build_live_server(token, config, port):
    """Use the existing actual Ollama adapter; count real completed chat calls."""
    calls = []

    def tracked(path,payload=None,**kwargs):
        result = local_request(path,payload,**kwargs)
        if path == "/api/chat":
            calls.append(path)
            logger.info("Actual QC model response received; applying strict source validation")
        return result

    state = ProxyState(SemanticAdapter(config,tracked),
                       max_idle_age=120,max_operation_age=150)
    if not state.probe():
        raise RuntimeError("Actual QC resident-model check failed")
    return ProxyServer(port,ProxyProtocol(state,token=token,max_body_bytes=65536)),calls


def live_config(model):
    return asdict(resident_config(model))
