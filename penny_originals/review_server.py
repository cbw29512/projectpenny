"""Read-only Penny review server. Python 3.9+, no third-party dependencies."""
import argparse
import hmac
import html
import json
import logging
import mimetypes
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

from penny_originals.owner_review import load_package

LOG = logging.getLogger(__name__)
MAX_RANGE = 16 * 1024 * 1024


def safe_asset(root, relative):
    """Keep every served file inside one immutable review directory."""
    try:
        base = Path(root).resolve(strict=True)
        candidate = (base / relative).resolve(strict=True)
        if not candidate.is_file() or base not in candidate.parents:
            raise ValueError("Review asset outside package")
        return candidate
    except (OSError, ValueError):
        LOG.exception("Unsafe or missing review asset: %s", relative)
        raise


def make_handler(root, token):
    """Bind a fixed review root and bearer secret to request handlers."""
    class ReviewHandler(BaseHTTPRequestHandler):
        def authorized(self):
            provided = self.headers.get("Authorization", "")
            return hmac.compare_digest(provided, "Bearer " + token)

        def do_GET(self):
            try:
                if not self.authorized():
                    self.send_error(401, "Authentication required")
                    return
                path = urlsplit(self.path).path
                if path == "/health":
                    self.reply(b'{"status":"ok"}', "application/json")
                elif path == "/":
                    self.index()
                elif path.startswith("/asset/"):
                    self.asset(unquote(path[len("/asset/"):]))
                else:
                    self.send_error(404)
            except (OSError, ValueError, json.JSONDecodeError):
                LOG.exception("Review request failed")
                self.send_error(404, "Review resource unavailable")

        def reply(self, data, content_type):
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(data)

        def index(self):
            review = load_package(Path(root) / "review.json")
            title = html.escape(review["title"])
            # Media URLs require the same bearer header as this page.
            # This endpoint is intended for an authenticated proxy/client;
            # a standalone browser player is a subsequent integration.
            payload = html.escape(json.dumps(review, indent=2))
            page = (f"<html><head><title>{title}</title></head>"
                    f"<body><h1>{title}</h1><p>Owner review: "
                    f"{html.escape(review['state'])}</p><pre>{payload}</pre>"
                    "<p>Media endpoints require bearer authentication.</p>"
                    "</body></html>")
            self.reply(page.encode("utf-8"), "text/html; charset=utf-8")

        def asset(self, relative):
            review = load_package(Path(root) / "review.json")
            if relative not in (review["video"], review["contact_sheet"],
                                review["captions"], review["technical_report"]):
                raise ValueError("Asset not listed in review manifest")
            path = safe_asset(root, relative)
            size = path.stat().st_size
            start, end = 0, size - 1
            range_header = self.headers.get("Range")
            if range_header:
                import re
                match = re.fullmatch(r"bytes=(\d+)-(\d*)", range_header)
                if not match:
                    self.send_error(416)
                    return
                start = int(match.group(1))
                end = min(int(match.group(2)), size - 1) if match.group(2) else min(start + MAX_RANGE - 1, size - 1)
                if start >= size or end < start:
                    self.send_error(416)
                    return
            if range_header:
                end = min(end, start + MAX_RANGE - 1)
            length = end - start + 1
            self.send_response(206 if range_header else 200)
            self.send_header("Content-Type", mimetypes.guess_type(path.name)[0] or "application/octet-stream")
            self.send_header("Content-Length", str(length))
            self.send_header("Accept-Ranges", "bytes")
            if range_header:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            with path.open("rb") as stream:
                stream.seek(start)
                remaining = length
                while remaining:
                    chunk = stream.read(min(65536, remaining))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    remaining -= len(chunk)

    return ReviewHandler


def main():
    try:
        parser = argparse.ArgumentParser()
        parser.add_argument("--root", required=True)
        parser.add_argument("--host", default="127.0.0.1")
        parser.add_argument("--port", type=int, default=8789)
        args = parser.parse_args()
        token = os.environ.get("PENNY_REVIEW_TOKEN", "")
        if len(token) < 32:
            raise ValueError("Set PENNY_REVIEW_TOKEN to a random secret of at least 32 characters")
        server = ThreadingHTTPServer((args.host, args.port), make_handler(args.root, token))
        LOG.info("Review service listening on %s:%s", args.host, args.port)
        server.serve_forever()
    except (OSError, ValueError):
        LOG.exception("Review service startup failed")
        raise


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    main()
