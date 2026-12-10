"""Bounded Research inference, with no tools, scheduling or board access."""
from dataclasses import dataclass
import logging
from threading import Lock

from penny.qc.adapter_config import AdapterConfig
from penny.qc.ollama_transport import local_request
from penny.qc.semantic_adapter import validate_residency
from penny.runtime.proposal_source_review import PROPOSAL_FIELDS

logger = logging.getLogger(__name__)


def proposal_schema():
    """Fixed output shape, derived from independent review contract.

    Grammar constraints do not prove evidence validity; the independent
    checker still validates exact fields, string bounds and literal quotes.
    """
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["proposal", "research_claims"],
        "properties": {
            "proposal": {
                "type": "object",
                "additionalProperties": False,
                "required": list(PROPOSAL_FIELDS),
                "properties": {field: {"type": "string"} for field in PROPOSAL_FIELDS},
            },
            "research_claims": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["source_id", "quote"],
                    "properties": {
                        "source_id": {"type": "string"},
                        "quote": {"type": "string"},
                    },
                },
            },
        },
    }



@dataclass(frozen=True)
class ResearchResult:
    content: str
    input_tokens: int
    output_tokens: int


class ResearchInference:
    """One explicit model and one bounded untrusted result per call.

    Residency checks are not a cross-process resource lease. The deployment
    must separately prevent unrelated workloads from changing this model.
    """

    def __init__(self, config, *, transport=local_request):
        if not isinstance(config, AdapterConfig) or config.context < 65536:
            raise ValueError("Research requires at least 65536 resident context")
        self.config = config
        self._transport = transport
        self._lock = Lock()

    def _call(self, path, payload=None):
        return self._transport(path, payload, timeout=self.config.timeout_seconds,
                               max_response_bytes=self.config.max_response_bytes)

    def check_resident(self):
        validate_residency(self.config, self._call("/api/ps")["models"], exclusive=True)

    def infer(self, prompt, *, max_result_bytes):
        """Return untrusted text only. Caller owns independent QC and transitions."""
        if not self._lock.acquire(blocking=False):
            raise RuntimeError("Research executor is busy")
        stage = "request-budget"
        try:
            cfg = self.config
            if (type(prompt) is not str or not prompt.strip()
                    or len(prompt.encode("utf-8")) > cfg.max_prompt_bytes):
                raise ValueError("Research prompt exceeds byte budget or is empty")
            if (type(max_result_bytes) is not int
                    or not 1 <= max_result_bytes <= cfg.max_response_bytes):
                raise ValueError("Invalid Research result budget")
            stage = "pre-inference-residency"
            self.check_resident()
            payload = {"model": cfg.model, "stream": False, "keep_alive": -1,
                       "messages": [{"role": "user", "content": prompt}],
                       "format": proposal_schema(),
                       "options": {"num_ctx": cfg.context,
                                   "num_predict": cfg.max_output_tokens,
                                   "temperature": cfg.temperature}}
            if cfg.think is not None:
                payload["think"] = cfg.think
            stage = "model-call"
            raw = self._call("/api/chat", payload)
            stage = "completion"
            if (raw.get("model") != cfg.model or raw.get("done") is not True
                    or raw.get("done_reason") != "stop"):
                if (raw.get("model") == cfg.model and raw.get("done") is True
                        and raw.get("done_reason") == "length"):
                    stage = "output-token-limit"
                raise ValueError("Incomplete or mismatched model reply")
            stage = "message-token-validation"
            msg = raw["message"]
            p, o = raw["prompt_eval_count"], raw["eval_count"]
            if (type(msg) is not dict or msg.get("role") != "assistant"
                    or msg.get("tool_calls")
                    or type(p) is not int or type(o) is not int or p < 0 or o < 0
                    or o > cfg.max_output_tokens or p+o > cfg.context):
                raise ValueError("Invalid Research response or token budget")
            stage = "result-byte-budget"
            content = msg["content"]
            if type(content) is not str or not 0 < len(content.encode("utf-8")) <= max_result_bytes:
                raise ValueError("Invalid Research output size")
            stage = "post-inference-residency"
            self.check_resident()
            return ResearchResult(content, p, o)
        except Exception as exc:
            logger.warning("Research inference stage %s refused (%s)", stage, type(exc).__name__)
            raise
        finally:
            self._lock.release()
