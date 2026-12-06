"""Development-only loopback HTTP boundary with bounded connection concurrency."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import logging
from socketserver import ThreadingMixIn
from threading import BoundedSemaphore

from .proxy_state import ProxyBusy, ProxyUnavailable

logger = logging.getLogger(__name__)


class ProxyServer(ThreadingMixIn, HTTPServer):
    daemon_threads = True
    request_queue_size = 4

    def __init__(self, port, protocol, *, socket_timeout=5, slots=4):
        if type(port) is not int or not 0 <= port <= 65535:
            raise ValueError("Invalid port")
        if type(slots) is not int or not 2 <= slots <= 8:
            raise ValueError("Invalid connection limit")
        if type(socket_timeout) is not int or not 1 <= socket_timeout <= 30:
            raise ValueError("Invalid socket timeout")
        self.protocol = protocol
        self.socket_timeout = socket_timeout
        self._slots = BoundedSemaphore(slots)
        super().__init__(("127.0.0.1", port), ProxyHandler)

    def process_request(self, request, client_address):
        if not self._slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            request.settimeout(self.socket_timeout)
            super().process_request(request, client_address)
        except Exception:
            self._slots.release()
            self.shutdown_request(request)
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._slots.release()

    def handle_error(self, request, client_address):
        logger.warning("QC HTTP connection failed")


class ProxyHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"

    def log_message(self, format, *args):
        # Do not put request paths, headers, credentials or artifacts in logs.
        return

    def _reply(self, status, payload):
        self.close_connection = True
        raw = json.dumps(payload, allow_nan=False, ensure_ascii=True,
                         separators=(",", ":")).encode("ascii")
        try:
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
        except (OSError, TimeoutError):
            logger.warning("QC HTTP response connection lost")

    def _authorized(self):
        values = self.headers.get_all("Authorization", [])
        if len(values) != 1 or not self.server.protocol.authenticated(values[0]):
            self._reply(401, {"error": "unauthorized"})
            return False
        return True

    def do_GET(self):
        if not self._authorized():
            return
        if self.path != "/v1/health":
            self._reply(404, {"error": "not-found"})
            return
        if self.headers.get_all("Transfer-Encoding") or self.headers.get_all("Content-Length"):
            self._reply(400, {"error": "unexpected-body"})
            return
        self._reply(200, self.server.protocol.state.heartbeat())

    def do_POST(self):
        if not self._authorized():
            return
        if self.path != "/v1/inspect":
            self._reply(404, {"error": "not-found"})
            return
        try:
            lengths = self.headers.get_all("Content-Length", [])
            types = self.headers.get_all("Content-Type", [])
            if (self.headers.get_all("Transfer-Encoding") or len(lengths) != 1
                    or len(types) != 1 or types[0] != "application/json"
                    or not lengths[0].isascii() or not lengths[0].isdigit()
                    or len(lengths[0]) > 10):
                raise ValueError("Invalid request framing")
            size = int(lengths[0])
            if size > self.server.protocol.max_body_bytes:
                self._reply(413, {"error": "body-too-large"})
                return
            if size <= 0:
                raise ValueError("Empty request")
            body = self.rfile.read(size)
            if len(body) != size:
                raise ValueError("Incomplete request")
            result = self.server.protocol.inspect(body)
        except (ValueError, UnicodeError, RecursionError):
            self._reply(400, {"error": "invalid-request"})
        except ProxyBusy:
            self._reply(409, {"error": "busy"})
        except ProxyUnavailable:
            self._reply(503, {"error": "unavailable"})
        except (OSError, TimeoutError):
            self._reply(408, {"error": "request-timeout"})
        except Exception as exc:
            logger.warning("QC HTTP inspection error (%s)", type(exc).__name__)
            self._reply(500, {"error": "internal"})
        else:
            self._reply(200, result)
