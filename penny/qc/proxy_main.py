"""Run the isolated QC development proxy with explicit configuration."""
import argparse
import logging
import os
from pathlib import Path
import signal
from threading import Event, Thread

from .adapter_config import AdapterConfig
from .common import exact_object
from .ollama_transport import strict_json
from .proxy_http import ProxyServer
from .proxy_protocol import ProxyProtocol
from .proxy_state import ProxyState
from .semantic_adapter import SemanticAdapter

logger = logging.getLogger(__name__)


def read_bounded(path, limit):
    with Path(path).open("rb") as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("Configuration exceeds byte limit")
    return raw


def load_settings(config_path, credential_path, *, inspection_enabled=True):
    """Validate protected settings without opening a listener or calling Ollama."""
    row = exact_object(strict_json(read_bounded(config_path, 16384)),
        ("adapter", "port", "max_body_bytes", "max_idle_age", "probe_interval", "max_operation_age"),
        "proxy configuration")
    # No default model or implicit environment override.
    cfg = AdapterConfig(**row["adapter"])
    interval = row["probe_interval"]
    if (type(interval) is not int or type(row["max_idle_age"]) is not int
            or not 1 <= interval < row["max_idle_age"]):
        raise ValueError("Invalid probe interval")
    if type(row["port"]) is not int or not 1024 <= row["port"] <= 65535:
        raise ValueError("Explicit nonprivileged port required")
    token = read_bounded(credential_path, 257).decode("ascii").rstrip("\n")
    state = ProxyState(SemanticAdapter(cfg, exclusive_residency=True), max_idle_age=row["max_idle_age"],
                       max_operation_age=row["max_operation_age"],
                       inspection_enabled=inspection_enabled)
    protocol = ProxyProtocol(state, token=token, max_body_bytes=row["max_body_bytes"])
    return row["port"], protocol, interval


def build(config_path, credential_path, *, inspection_enabled=True):
    port, protocol, interval = load_settings(config_path, credential_path,
                                             inspection_enabled=inspection_enabled)
    return ProxyServer(port, protocol), interval


def serve(server, interval):
    stop = Event()

    def probe_loop():
        while not stop.is_set():
            server.protocol.state.probe()
            stop.wait(interval)

    def terminate(signum, frame):
        stop.set()

    signal.signal(signal.SIGTERM, terminate)
    signal.signal(signal.SIGINT, terminate)
    probe = Thread(target=probe_loop, daemon=True, name="qc-dependency-probe")
    probe.start()
    server.timeout = 0.5
    try:
        logger.info("QC proxy listening on loopback")
        while not stop.is_set():
            if server.protocol.state.deadline_exceeded():
                raise RuntimeError("QC operation exceeded wall-clock deadline")
            server.handle_request()
    finally:
        stop.set()
        server.server_close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True)
    parser.add_argument("--qualification-only", action="store_true",
                        help="Probe residency but refuse all inspection requests")
    args = parser.parse_args()
    try:
        directory = os.environ.get("CREDENTIALS_DIRECTORY")
        if not directory:
            raise ValueError("Systemd credential directory required")
        # Production requires an independent root-provisioned approval and report.
        # Validate the exact parsed settings before creating a listening socket.
        raw = read_bounded(args.config, 16384)
        port, protocol, interval = load_settings(
            args.config, Path(directory) / "qc-token",
            inspection_enabled=not args.qualification_only)
        if read_bounded(args.config, 16384) != raw:
            raise ValueError("Configuration changed during startup")
        if not args.qualification_only:
            from .activation_gate import authorize
            if port != 18883:
                raise ValueError("Unexpected production QC port")
            authorize(raw, protocol.state.adapter.config, directory)
        server = ProxyServer(port, protocol)
        serve(server, interval)
        return 0
    except Exception as exc:
        logger.error("QC proxy stopped (%s)", type(exc).__name__)
        return 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
