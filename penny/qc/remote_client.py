"""Verify remote observations before they enter the review evidence ledger."""
from hashlib import sha256
import logging
from time import time

from .adapter_config import AdapterConfig, sampling_evidence
from .common import exact_object, uuid_text
from .heartbeat import validate_heartbeat
from .remote_transport import ProxyTransport

logger = logging.getLogger(__name__)


class RemoteClient:
    def __init__(self, transport, config, *, limits, max_health_age, clock=time):
        if not isinstance(transport, ProxyTransport) or not isinstance(config, AdapterConfig):
            raise ValueError("Explicit transport and model configuration required")
        if type(max_health_age) is not int or not 1 <= max_health_age <= 300:
            raise ValueError("Invalid heartbeat freshness limit")
        self.transport, self.config = transport, config
        self.limits, self.max_health_age, self.clock = limits, max_health_age, clock

    def health(self):
        # Sample the receiver clock after the response. A legitimate heartbeat
        # may be generated in the next second while the request is in flight.
        payload = self.transport.request("/v1/health")
        now = int(self.clock())
        row = validate_heartbeat(payload, limits=self.limits, now=now)
        if now - row["checked_at"] > self.max_health_age:
            raise RuntimeError("QC heartbeat is stale")
        if (row["status"] != "failed" and
                (row["model"] != self.config.model or row["model_digest"] != self.config.model_digest)):
            raise ValueError("QC heartbeat model mismatch")
        return row

    def inspect(self, review_id, criterion, artifact):
        try:
            uuid_text(review_id, "review ID")
            if (type(criterion) is not str or not criterion.strip() or len(criterion) > 4000
                    or type(artifact) is not bytes or len(artifact) > self.config.max_prompt_bytes):
                raise ValueError("Invalid remote inspection input")
            cfg = self.config
            decoded = artifact.decode("utf-8", errors="strict")
            source_hash = sha256(artifact).hexdigest()
            criterion_hash = sha256(criterion.encode("utf-8", errors="strict")).hexdigest()
            if self.health()["status"] != "ready":
                raise RuntimeError("QC proxy is not ready")
            raw = self.transport.request("/v1/inspect", {
                "schema": "penny-qc-inspect/v1", "review_id": review_id,
                "criterion": criterion, "artifact": decoded, "artifact_sha256": source_hash})
            sampling = sampling_evidence(cfg.temperature)
            row = exact_object(raw, ("schema", "review_id", "artifact_sha256", "criterion_sha256",
                "observation", "model", "model_digest", "context", "think", "max_output_tokens",
                "prompt_eval_count", "eval_count") + tuple(sampling), "remote observation")
            expected = {"schema": "penny-qc-observation/v1", "review_id": review_id,
                "artifact_sha256": source_hash, "criterion_sha256": criterion_hash,
                "model": cfg.model, "model_digest": cfg.model_digest, "context": cfg.context,
                "think": cfg.think, "max_output_tokens": cfg.max_output_tokens, **sampling}
            if any(type(row[k]) is not type(v) or row[k] != v for k, v in expected.items()):
                raise ValueError("Remote observation identity or model mismatch")
            p, o = row["prompt_eval_count"], row["eval_count"]
            if (type(p) is not int or type(o) is not int or p < 0 or o < 0
                    or o > cfg.max_output_tokens or p + o > cfg.context):
                raise ValueError("Remote observation exceeds token budget")
            obs = exact_object(row["observation"], ("status", "line", "quote", "reason"),
                               "remote source evidence")
            if (obs["status"] not in ("satisfied", "violated", "blocked")
                    or type(obs["quote"]) is not str or type(obs["reason"]) is not str
                    or not obs["reason"].strip() or len(obs["reason"]) > 2000):
                raise ValueError("Invalid remote observation")
            lines = decoded.splitlines()
            number = obs["line"]
            if obs["status"] == "blocked":
                if number is not None or obs["quote"] != "":
                    raise ValueError("Blocked response cannot claim source proof")
            elif (type(number) is not int or not 1 <= number <= len(lines)
                    or not obs["quote"].strip() or lines[number - 1] != obs["quote"]):
                raise ValueError("Remote observation source line mismatch")
            return {k: row[k] for k in ("observation", "model", "model_digest", "context",
                "think", "max_output_tokens", "prompt_eval_count", "eval_count") + tuple(sampling)}
        except Exception as exc:
            logger.warning("QC remote observation rejected (%s)", type(exc).__name__)
            raise
