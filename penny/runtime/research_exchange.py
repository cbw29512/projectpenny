"""Research inference exchange over a separately authenticated role channel.

Hashes bind bytes and prevent accidental substitution; they do not authenticate
a peer. No transport, credentials, task transitions or production authority.
"""
from dataclasses import asdict
import logging
from secrets import token_hex

from penny.qc.common import canonical_sha256, digest, exact_object, integer
from penny.runtime.research_inference import ResearchInference, ResearchResult

logger = logging.getLogger(__name__)
REQUEST = "penny.research-inference-request/v1"
RESPONSE = "penny.research-inference-response/v1"


def validate_request(config, request):
    """Target uses its locally provisioned config, never model-selected settings."""
    try:
        exact_object(request, ("schema", "request_id", "config_sha256", "prompt",
                               "max_result_bytes"), "Research request")
        if (request["schema"] != REQUEST
                or request["config_sha256"] != canonical_sha256(asdict(config))):
            raise ValueError("Research request configuration differs")
        digest(request["request_id"], "Research request ID")
        prompt = request["prompt"]
        if (type(prompt) is not str or not prompt.strip()
                or len(prompt.encode("utf-8")) > config.max_prompt_bytes):
            raise ValueError("Invalid Research exchange prompt")
        limit = integer(request["max_result_bytes"], "Research result bytes",
                        config.max_response_bytes)
        if not limit:
            raise ValueError("Missing Research result budget")
        return request
    except Exception as exc:
        logger.warning("Research request refused (%s)", type(exc).__name__)
        raise


def make_request(config, prompt, *, max_result_bytes):
    """Generate a fresh request for exactly one already-prepared assignment."""
    return validate_request(config, {"schema": REQUEST, "request_id": token_hex(32),
        "config_sha256": canonical_sha256(asdict(config)), "prompt": prompt,
        "max_result_bytes": max_result_bytes})


def execute_request(executor, request):
    """Target handles inference only, returning no native authority or tools."""
    try:
        if type(executor) is not ResearchInference:
            raise ValueError("Explicit bounded Research executor required")
        validate_request(executor.config, request)
        identity = canonical_sha256(request)
        result = executor.infer(request["prompt"],
                                max_result_bytes=request["max_result_bytes"])
        return {"schema": RESPONSE, "request_sha256": identity,
                "request_id": request["request_id"], "result": asdict(result)}
    except Exception as exc:
        logger.warning("Research target exchange stopped (%s)", type(exc).__name__)
        raise


def validate_response(config, request, response):
    """Dispatcher must check the reply against its own retained request."""
    try:
        validate_request(config, request)
        exact_object(response, ("schema", "request_sha256", "request_id", "result"),
                     "Research response")
        if (response["schema"] != RESPONSE
                or response["request_sha256"] != canonical_sha256(request)
                or response["request_id"] != request["request_id"]):
            raise ValueError("Research response does not bind this request")
        result = exact_object(response["result"], ("content", "input_tokens",
                              "output_tokens"), "Research result")
        p = integer(result["input_tokens"], "Research input tokens", config.context)
        o = integer(result["output_tokens"], "Research output tokens",
                    config.max_output_tokens)
        content = result["content"]
        if (p+o > config.context or type(content) is not str
                or not 0 < len(content.encode("utf-8")) <= request["max_result_bytes"]):
            raise ValueError("Research response exceeds approved budget")
        return ResearchResult(content, p, o)
    except Exception as exc:
        logger.warning("Research response refused (%s)", type(exc).__name__)
        raise
