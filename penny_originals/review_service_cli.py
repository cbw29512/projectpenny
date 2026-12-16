"""Launch Penny's private review service without exposing the home network."""
import argparse
import logging
import os
from http.server import ThreadingHTTPServer
from pathlib import Path

LOG = logging.getLogger(__name__)


def main(make_handler):
    logging.basicConfig(level=logging.INFO)
    try:
        parser = argparse.ArgumentParser()
        parser.add_argument("--root", required=True, help="One review package or a queue directory")
        parser.add_argument("--host", default="127.0.0.1")
        parser.add_argument("--port", type=int, default=8789)
        args = parser.parse_args()
        if args.host != "127.0.0.1":
            raise ValueError("Review service may bind only to the private IPv4 loopback address")
        token = os.environ.get("PENNY_REVIEW_TOKEN", "")
        if len(token) < 32:
            raise ValueError("Set PENNY_REVIEW_TOKEN to a random secret of at least 32 characters")
        root = Path(args.root).expanduser().resolve(strict=True)
        server = ThreadingHTTPServer((args.host, args.port), make_handler(root, token))
        LOG.info("Penny review server listening on %s:%s", args.host, args.port)
        server.serve_forever()
    except (OSError, ValueError):
        LOG.exception("Review service startup failed")
        raise
