"""Authenticated owner-review HTTP server; local loopback only in deployment."""
import base64
import hmac
import logging
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, unquote, urlsplit

from penny_originals.dashboard_view import render_dashboard
from penny_originals.owner_decisions import decide
from penny_originals.review_detail_view import render_detail
from penny_originals.review_media import safe_asset, stream_asset, review_assets_available
from penny_originals.review_repository import ReviewRepository
from penny_originals.revision_link import matching_replacements

LOG = logging.getLogger(__name__)


def make_handler(root, token):
    repository = ReviewRepository(root)
    bearer = ("Bearer " + token).encode()
    basic = b"Basic " + base64.b64encode(("owner:" + token).encode())

    class ReviewHandler(BaseHTTPRequestHandler):
        def authorized(self):
            provided = self.headers.get("Authorization", "").encode("utf-8")
            return hmac.compare_digest(provided, bearer) | hmac.compare_digest(provided, basic)

        def auth_required(self):
            self.send_response(401)
            self.send_header("WWW-Authenticate", 'Basic realm="Penny Review", charset="UTF-8"')
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def do_POST(self):
            try:
                if not self.authorized():
                    self.auth_required()
                    return
                origin = urlsplit(self.headers.get("Origin", ""))
                if origin.scheme != "http" or origin.netloc != self.headers.get("Host", ""):
                    self.send_error(403, "Cross-origin decision refused")
                    return
                if urlsplit(self.path).path != "/decision":
                    self.send_error(404)
                    return
                if self.headers.get_content_type() != "application/x-www-form-urlencoded":
                    self.send_error(415)
                    return
                length = int(self.headers.get("Content-Length", "0"))
                if not 1 <= length <= 8192:
                    self.send_error(413)
                    return
                form = parse_qs(self.rfile.read(length).decode("utf-8"),
                                keep_blank_values=True, max_num_fields=8)
                if any(len(values) != 1 for values in form.values()):
                    raise ValueError("Ambiguous form fields")
                package, record = repository.package(form.get("job_id", [""])[0] or None)
                if "revision" in record and not matching_replacements(package.parent, [record]):
                    self.send_error(409, "Revision evidence is incomplete")
                    return
                if record["state"] == "AWAITING_OWNER" and not review_assets_available(package, record):
                    self.send_error(409, "Review assets unavailable")
                    return
                decide(package, form.get("action", [""])[0], form.get("reason", [""])[0])
                self.send_response(303)
                self.send_header("Location", "/")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
            except (BrokenPipeError, ConnectionResetError):
                LOG.debug("Browser closed decision connection")
            except (OSError, ValueError, TypeError):
                LOG.exception("Owner decision request failed")
                self.send_error(400, "Decision rejected")

        def do_GET(self):
            self.read_resource(head=False)

        def do_HEAD(self):
            self.read_resource(head=True)

        def read_resource(self, head):
            try:
                if not self.authorized():
                    self.auth_required()
                    return
                path = urlsplit(self.path).path
                if path == "/health":
                    self.reply(b'{"status":"ok"}', "application/json", head)
                elif path == "/":
                    if repository.single:
                        package, record = repository.package()
                        self.render_review(package, record, True, head)
                    else:
                        self.reply(render_dashboard(repository.root).encode("utf-8"), "text/html; charset=utf-8", head)
                elif path.startswith("/review/"):
                    package, record = repository.package(unquote(path[len("/review/"):]))
                    self.render_review(package, record, False, head)
                elif path.startswith("/asset/"):
                    remainder = unquote(path[len("/asset/"):])
                    if repository.single:
                        package, record = repository.package()
                        relative = remainder
                    else:
                        job_id, relative = remainder.split("/", 1)
                        package, record = repository.package(job_id)
                    stream_asset(self, package, record, relative, head)
                else:
                    self.send_error(404)
            except (BrokenPipeError, ConnectionResetError):
                LOG.debug("Browser closed review connection")
            except (OSError, ValueError, TypeError):
                LOG.warning("Review resource unavailable", exc_info=True)
                self.send_error(404, "Review resource unavailable")

        def reply(self, data, content_type, head=False):
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            if not head:
                self.wfile.write(data)

        def render_review(self, package, record, single, head):
            verified = "revision" not in record or bool(matching_replacements(package.parent, [record]))
            available = record["state"] != "AWAITING_OWNER" or review_assets_available(package, record)
            self.reply(render_detail(record, single, reviewable=verified and available,
                                     assets_available=available).encode("utf-8"),
                       "text/html; charset=utf-8", head)

    return ReviewHandler


if __name__ == "__main__":
    from penny_originals.review_service_cli import main
    main(make_handler)
