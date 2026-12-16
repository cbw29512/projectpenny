"""Read-only, bounded probes for the existing MacBookAI production toolchain."""
import http.client
import json
import logging
import subprocess
from pathlib import Path

LOG = logging.getLogger(__name__)
MAX_BYTES = 512 * 1024


def command(args, limit=4096):
    """Read host statistics only; no renderer, model or installer is launched."""
    try:
        result = subprocess.run(args, capture_output=True, text=True, check=True, timeout=5)
        if len(result.stdout) > limit:
            return {"status": "unavailable", "error": "output_limit"}
        return {"status": "observed", "value": result.stdout.strip()}
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        LOG.warning("Host probe unavailable: %s (%s)", Path(args[0]).name, type(exc).__name__)
        return {"status": "unavailable", "error": type(exc).__name__}


def get_local(port, route):
    """Use only direct loopback GETs: no redirects, credentials, or proxy."""
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
    try:
        conn.request("GET", route, headers={"Accept": "application/json"})
        response = conn.getresponse()
        if response.status != 200:
            return {"status": "unavailable", "http_status": response.status}
        raw = response.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise ValueError("Response exceeded inventory limit")
        return {"status": "observed", "value": json.loads(raw)}
    except (OSError, ValueError, http.client.HTTPException) as exc:
        LOG.info("Local probe unavailable: %d %s (%s)", port, route, type(exc).__name__)
        return {"status": "unavailable", "error": type(exc).__name__}
    finally:
        conn.close()


def _select(value, keys):
    if not isinstance(value, dict):
        raise ValueError("Expected an object")
    return {key: value[key] for key in keys if key in value and
            isinstance(value[key], (str, int, float, bool, type(None)))}


def _project(result, transform):
    """Keep only relevant facts; never print raw server records or workflow prompts."""
    if result["status"] != "observed":
        return result
    try:
        return {"status": "observed", "value": transform(result["value"])}
    except (AttributeError, KeyError, TypeError, ValueError):
        LOG.warning("Unsupported local service response shape")
        return {"status": "unavailable", "error": "unexpected_response_shape"}


def _models(value):
    rows = value["models"]
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        raise ValueError("Invalid model list")
    return {"count": len(rows), "models": [
        _select(row, ("name", "model", "size", "size_vram", "context_length"))
        for row in rows[:80]]}


def _comfy_stats(value):
    devices = value["devices"]
    if not isinstance(devices, list) or any(not isinstance(device, dict) for device in devices):
        raise ValueError("Invalid device list")
    return {
        "system": _select(value["system"], ("os", "ram_total", "ram_free", "comfyui_version",
                                            "python_version", "pytorch_version")),
        "devices": [_select(device, ("name", "type", "vram_total", "vram_free",
                                      "torch_vram_total", "torch_vram_free")) for device in devices[:8]],
    }


def _queue_size(value):
    count = value["exec_info"]["queue_remaining"]
    if type(count) is not int or count < 0:
        raise ValueError("Invalid queue count")
    return {"queue_remaining": count}


def _model_files(value):
    if not isinstance(value, list) or any(not isinstance(row, str) for row in value):
        raise ValueError("Invalid model file list")
    return {"count": len(value), "files": [name[:300] for name in value[:80]]}


def ollama(port=11434):
    return {
        "installed_models": _project(get_local(port, "/api/tags"), _models),
        "loaded_models": _project(get_local(port, "/api/ps"), _models),
    }


def comfyui(port=8188):
    stats = _project(get_local(port, "/system_stats"), _comfy_stats)
    # Do not spend more time querying an offline service. A non-default port
    # can be supplied explicitly; unavailable means unknown, not absent.
    if stats["status"] != "observed":
        return {"system": stats, "queue": {"status": "not_checked"}, "models": {}}
    return {
        "system": stats,
        "queue": _project(get_local(port, "/prompt"), _queue_size),
        "models": {folder: _project(get_local(port, "/models/" + folder), _model_files)
                   for folder in ("checkpoints", "diffusion_models", "unet", "loras",
                                  "controlnet", "clip_vision", "ipadapter")},
    }
