"""Narrow authenticated wire contract. No file or raw Ollama operations."""
from hashlib import sha256
from hmac import compare_digest
import logging

from .common import digest, exact_object, uuid_text
from .ollama_transport import strict_json

logger = logging.getLogger(__name__)


class ProxyProtocol:
    def __init__(self, state, *, token, max_body_bytes):
        if (type(token) is not str or not 32 <= len(token) <= 256
                or not token.isascii() or not all(c.isalnum() or c in "-_" for c in token)):
            raise ValueError("Invalid proxy credential")
        if type(max_body_bytes) is not int or not 1 <= max_body_bytes <= 2 * 1024 * 1024:
            raise ValueError("Invalid request byte limit")
        self.state = state
        self._token = ("Bearer " + token).encode("ascii")
        self.max_body_bytes = max_body_bytes

    def authenticated(self, authorization):
        try:
            return (type(authorization) is str and len(authorization) <= 263
                    and compare_digest(authorization.encode("ascii"), self._token))
        except UnicodeError:
            return False

    def inspect(self, body):
        try:
            if type(body) is not bytes or not 1 <= len(body) <= self.max_body_bytes:
                raise ValueError("Invalid inspection body size")
            row = exact_object(strict_json(body.decode("utf-8", errors="strict")),
                ("schema", "review_id", "criterion", "artifact", "artifact_sha256"),
                "proxy inspection")
            if row["schema"] != "penny-qc-inspect/v1":
                raise ValueError("Unsupported inspection schema")
            uuid_text(row["review_id"], "review ID")
            criterion = row["criterion"]
            if type(criterion) is not str or not criterion.strip() or len(criterion) > 4000:
                raise ValueError("Invalid criterion")
            criterion_bytes = criterion.encode("utf-8", errors="strict")
            if type(row["artifact"]) is not str:
                raise ValueError("Artifact must be text")
            artifact = row["artifact"].encode("utf-8", errors="strict")
            if len(artifact) > self.state.adapter.config.max_prompt_bytes:
                raise ValueError("Artifact exceeds prompt byte limit")
            if sha256(artifact).hexdigest() != digest(row["artifact_sha256"], "artifact digest"):
                raise ValueError("Artifact digest mismatch")
        except (ValueError, TypeError, UnicodeError, RecursionError) as exc:
            logger.warning("QC proxy request rejected (%s)", type(exc).__name__)
            raise ValueError("Invalid inspection request") from exc
        observation = self.state.inspect(row["review_id"], criterion, artifact)
        return {"schema": "penny-qc-observation/v1", "review_id": row["review_id"],
                "artifact_sha256": row["artifact_sha256"],
                "criterion_sha256": sha256(criterion_bytes).hexdigest(),
                **observation}
