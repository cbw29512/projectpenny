"""Run the existing semantic examination using the exact staged QC settings."""
import argparse
import logging
from pathlib import Path

from .ollama_transport import local_request
from .proxy_main import load_settings
from .semantic_exam import run
from .semantic_report import verify_report
from .semantic_exam_suites import SUITES

logger = logging.getLogger(__name__)


def staged_config(config_path, credential_path):
    # Use the same validation as the service, without binding a port.
    port, protocol, _ = load_settings(config_path, credential_path,
                                      inspection_enabled=False)
    if port != 18883:
        raise ValueError("Unexpected staged QC port")
    return protocol.state.adapter.config


def exclusive_transport(config, transport=local_request):
    """Reject other resident models; this is not a shared GPU reservation."""
    def call(path, payload=None, **kwargs):
        try:
            # Check before every chat, not just at examination startup.
            if path == "/api/chat":
                inventory = transport("/api/ps", timeout=5, max_response_bytes=65536)
                rows = inventory["models"]
                if (len(rows) != 1 or rows[0]["name"] != config.model
                        or rows[0]["digest"] != config.model_digest
                        or rows[0]["context_length"] != config.context):
                    raise RuntimeError("Exclusive resident candidate unavailable")
            result = transport(path, payload, **kwargs)
            if path == "/api/ps":
                rows = result["models"]
                if len(rows) != 1 or rows[0]["name"] != config.model:
                    raise RuntimeError("Competing or absent resident model")
            return result
        except Exception as exc:
            logger.warning("Staged examination transport stopped (%s)", type(exc).__name__)
            raise
    return call


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True)
    parser.add_argument("--credential", required=True)
    parser.add_argument("--suite", choices=SUITES, default=SUITES[1])
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--output", help="New private JSONL diagnostic report")
    group.add_argument("--verify", help="Existing trusted private diagnostic report")
    args = parser.parse_args()
    try:
        cfg = staged_config(args.config, args.credential)
        if args.output:
            # The exam creates a new report exclusively and does not overwrite.
            import os
            os.umask(0o077)
            if run(cfg, Path(args.output), transport=exclusive_transport(cfg), suite=args.suite) != 0:
                return 1
        report = args.output or args.verify
        evidence = verify_report(report, cfg, suite=args.suite)
        print("Exact staged semantic diagnostic validated: " +
              evidence["report_sha256"])
        print("Diagnostic only: no production authorization or service change.")
        return 0
    except Exception as exc:
        logger.error("Staged semantic diagnostic refused (%s)", type(exc).__name__)
        return 2


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
