"""Fixed loopback HTTP client; credentials are never logged."""
import http.client
import logging

from .common import canonical_bytes
from .ollama_transport import strict_json

logger = logging.getLogger(__name__)


class ProxyTransport:
    def __init__(self, *, port, token, timeout, max_request_bytes, max_response_bytes):
        if type(port) is not int or not 1024 <= port <= 65535:
            raise ValueError("Invalid forwarded loopback port")
        if (type(token) is not str or not 32 <= len(token) <= 256
                or not token.isascii() or not all(c.isalnum() or c in "-_" for c in token)):
            raise ValueError("Invalid reviewer credential")
        for value, cap in ((timeout, 1200), (max_request_bytes, 2 * 1024 * 1024),
                           (max_response_bytes, 8 * 1024 * 1024)):
            if type(value) is not int or not 1 <= value <= cap:
                raise ValueError("Invalid client limit")
        self.port, self.timeout = port, timeout
        self.max_request_bytes, self.max_response_bytes = max_request_bytes, max_response_bytes
        self._authorization = "Bearer " + token

    def request(self, path, payload=None):
        if (path not in ("/v1/health", "/v1/inspect")
                or (path == "/v1/health" and payload is not None)
                or (path == "/v1/inspect" and type(payload) is not dict)):
            raise ValueError("Unsupported proxy operation")
        connection = None
        try:
            raw = None if payload is None else canonical_bytes(payload)
            if raw is not None and len(raw) > self.max_request_bytes:
                raise ValueError("Proxy request exceeds byte limit")
            headers = {"Authorization": self._authorization}
            if raw is not None:
                headers["Content-Type"] = "application/json"
            # http.client never follows redirects or environment proxies.
            # Health is a cached sample, not an inference operation. Do not
            # inherit a several-minute inference timeout when checking readiness.
            timeout = min(self.timeout, 5) if path == "/v1/health" else self.timeout
            connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=timeout)
            connection.request("GET" if raw is None else "POST", path, body=raw, headers=headers)
            response = connection.getresponse()
            if response.status != 200:
                raise RuntimeError(f"QC proxy returned HTTP {response.status}")
            lengths = [v for k, v in response.getheaders() if k.lower() == "content-length"]
            types = [v for k, v in response.getheaders() if k.lower() == "content-type"]
            if (len(lengths) != 1 or not lengths[0].isascii() or not lengths[0].isdigit()
                    or len(lengths[0]) > 10 or types != ["application/json"]
                    or response.getheader("Transfer-Encoding") is not None):
                raise ValueError("Invalid proxy response framing")
            size = int(lengths[0])
            if not 1 <= size <= self.max_response_bytes:
                raise ValueError("Proxy response exceeds byte limit")
            data = response.read(size)
            if len(data) != size:
                raise ValueError("Incomplete proxy response")
            return strict_json(data.decode("utf-8", errors="strict"))
        except Exception as exc:
            logger.warning("QC client transport failed (%s)", type(exc).__name__)
            raise
        finally:
            if connection is not None:
                connection.close()
