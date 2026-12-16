"""Authenticated browser review queue for Penny. Python 3.9+, standard library only."""
import argparse
import base64
import hmac
import html
import json
import logging
import mimetypes
import os
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from penny_originals.owner_review import load_package
from penny_originals.owner_decisions import decide

LOG = logging.getLogger(__name__)
MAX_RANGE = 16 * 1024 * 1024
JOB_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def safe_asset(root, relative):
    """Resolve a listed asset without permitting symlink or traversal escapes."""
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
    """Create an authenticated handler for either one package or a queue directory."""
    queue_root = Path(root).resolve(strict=True)

    class ReviewHandler(BaseHTTPRequestHandler):
        def authorized(self):
            provided = self.headers.get("Authorization", "")
            bearer = hmac.compare_digest(provided, "Bearer " + token)
            basic_value = base64.b64encode(("owner:" + token).encode("utf-8")).decode("ascii")
            basic = hmac.compare_digest(provided, "Basic " + basic_value)
            return bearer or basic

        def auth_required(self):
            self.send_response(401)
            self.send_header("WWW-Authenticate", 'Basic realm="Penny Review", charset="UTF-8"')
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def package_root(self, job_id=None):
            if (queue_root / "review.json").is_file():
                package = queue_root
                record = load_package(package / "review.json")
                if job_id and job_id != record["job_id"]:
                    raise ValueError("Unknown review job")
                return package, record
            if not job_id or not JOB_ID.fullmatch(job_id):
                raise ValueError("A valid review job ID is required")
            package = (queue_root / job_id).resolve(strict=True)
            if queue_root not in package.parents or not (package / "review.json").is_file():
                raise ValueError("Unknown review job")
            record = load_package(package / "review.json")
            if record["job_id"] != job_id:
                raise ValueError("Review directory and job ID disagree")
            return package, record

        def do_POST(self):
            try:
                if not self.authorized():
                    self.auth_required()
                    return
                origin = self.headers.get("Origin", "")
                host = self.headers.get("Host", "")
                if not origin or urlsplit(origin).netloc != host:
                    self.send_error(403, "Cross-origin decision refused")
                    return
                if urlsplit(self.path).path != "/decision":
                    self.send_error(404)
                    return
                length = int(self.headers.get("Content-Length", "0"))
                if length < 1 or length > 8192:
                    self.send_error(413)
                    return
                form = parse_qs(self.rfile.read(length).decode("utf-8"), keep_blank_values=True)
                job_id = form.get("job_id", [""])[0] or None
                package, _ = self.package_root(job_id)
                decide(package, form.get("action", [""])[0], form.get("reason", [""])[0])
                self.send_response(303)
                self.send_header("Location", "/" if (queue_root / "review.json").is_file() else "/")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
            except (OSError, ValueError, TypeError, UnicodeDecodeError):
                LOG.exception("Owner decision request failed")
                self.send_error(400, "Decision rejected")

        def do_GET(self):
            try:
                if not self.authorized():
                    self.auth_required()
                    return
                path = urlsplit(self.path).path
                if path == "/health":
                    self.reply(b'{"status":"ok"}', "application/json")
                elif path == "/":
                    if (queue_root / "review.json").is_file():
                        package, record = self.package_root()
                        self.render_review(package, record, single=True)
                    else:
                        self.render_queue()
                elif path.startswith("/review/"):
                    job_id = unquote(path[len("/review/"):])
                    package, record = self.package_root(job_id)
                    self.render_review(package, record, single=False)
                elif path.startswith("/asset/"):
                    parts = unquote(path[len("/asset/"):]).split("/", 1)
                    if (queue_root / "review.json").is_file():
                        if len(parts) != 1:
                            raise ValueError("Invalid asset path")
                        package, record = self.package_root()
                        self.asset(package, record, parts[0])
                    else:
                        if len(parts) != 2:
                            raise ValueError("Invalid queue asset path")
                        package, record = self.package_root(parts[0])
                        self.asset(package, record, parts[1])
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

        def render_queue(self):
            cards = []
            for package in sorted(queue_root.iterdir()):
                if not package.is_dir() or not (package / "review.json").is_file():
                    continue
                try:
                    record = load_package(package / "review.json")
                    if record["job_id"] != package.name:
                        raise ValueError("Directory/job ID mismatch")
                    title = html.escape(record["title"])
                    job_id = html.escape(record["job_id"], quote=True)
                    state = html.escape(record["state"])
                    cards.append(
                        f'<li><a href="/review/{job_id}"><b>{title}</b></a> '
                        f'<span>{state}</span></li>')
                except (OSError, ValueError):
                    LOG.exception("Skipping invalid review package %s", package)
            body = "".join(cards) if cards else "<li>No videos waiting for review.</li>"
            page = ("<!doctype html><html><head><meta charset=utf-8>"
                    "<meta name=viewport content='width=device-width,initial-scale=1'>"
                    "<meta http-equiv=refresh content=15>"
                    "<title>Penny Review Queue</title>"
                    "<style>body{font:16px system-ui;max-width:900px;margin:2rem auto;padding:0 1rem}"
                    "li{padding:1rem;border-bottom:1px solid #ddd}a{color:inherit}</style></head>"
                    f"<body><h1>Penny Review</h1><p>Review queue</p><ul>{body}</ul></body></html>")
            self.reply(page.encode("utf-8"), "text/html; charset=utf-8")

        def render_review(self, package, review, single):
            title = html.escape(review["title"])
            job_id = html.escape(review["job_id"], quote=True)
            asset_prefix = "/asset" if single else "/asset/" + job_id
            video = html.escape(asset_prefix + "/" + review["video"], quote=True)
            sheet = html.escape(asset_prefix + "/" + review["contact_sheet"], quote=True)
            state = html.escape(review["state"])
            reason = html.escape(review.get("owner_reason", ""))
            closed = review["state"] in ("APPROVED", "DISAPPROVED", "CHANGES_REQUESTED")
            hidden_job = "" if single else f'<input type="hidden" name="job_id" value="{job_id}">'
            controls = "" if closed else (
                '<form method="post" action="/decision">' + hidden_job +
                '<button name="action" value="approve">Approve</button></form>'
                '<form method="post" action="/decision">' + hidden_job +
                '<textarea name="reason" required minlength="5" maxlength="2000" '
                'placeholder="Explain what Penny must change"></textarea>'
                '<button name="action" value="regenerate">Regenerate with reason</button></form>'
                '<form method="post" action="/decision">' + hidden_job +
                '<textarea name="reason" maxlength="2000" placeholder="Optional disapproval note"></textarea>'
                '<button name="action" value="disapprove" '
                'onclick="return confirm(&quot;Delete generated review outputs? Original sources are retained.&quot;)">'
                'Disapprove and delete outputs</button></form>')
            back = "" if single else '<p><a href="/">Back to review queue</a></p>'
            page = (f"<!doctype html><html><head><meta charset=utf-8>"
                    f"<meta name=viewport content='width=device-width,initial-scale=1'>"
                    f"<title>{title} — Penny Review</title>"
                    "<style>body{font:16px system-ui;max-width:900px;margin:2rem auto;padding:0 1rem}"
                    "video,img{width:100%;max-height:70vh;object-fit:contain;background:#111}"
                    "textarea{display:block;width:100%;min-height:90px;margin:1rem 0}"
                    "button{padding:.8rem 1.2rem;margin:.4rem;cursor:pointer}</style></head>"
                    f"<body>{back}<h1>{title}</h1><p>Review state: <b>{state}</b></p>"
                    f"<video controls preload=metadata src='{video}'></video>"
                    f"<h2>Contact sheet</h2><img src='{sheet}' alt='Video contact sheet'>"
                    f"<p>{reason}</p>{controls}"
                    "<p>Approval does not publish. Disapproval removes generated review outputs only.</p>"
                    "</body></html>")
            self.reply(page.encode("utf-8"), "text/html; charset=utf-8")

        def asset(self, package, review, relative):
            if relative not in (review["video"], review["contact_sheet"],
                                review["captions"], review["technical_report"]):
                raise ValueError("Asset not listed in review manifest")
            path = safe_asset(package, relative)
            size = path.stat().st_size
            if size < 1:
                raise ValueError("Review asset is empty")
            start, end = 0, size - 1
            range_header = self.headers.get("Range")
            if range_header:
                match = re.fullmatch(r"bytes=(\d+)-(\d*)", range_header)
                if not match:
                    self.send_error(416)
                    return
                start = int(match.group(1))
                end = min(int(match.group(2)), size - 1) if match.group(2) else min(start + MAX_RANGE - 1, size - 1)
                if start >= size or end < start:
                    self.send_error(416)
                    return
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
        parser.add_argument("--root", required=True, help="One review package or a queue directory of packages")
        parser.add_argument("--host", default="127.0.0.1")
        parser.add_argument("--port", type=int, default=8789)
        args = parser.parse_args()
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


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    main()
