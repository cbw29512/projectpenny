"""Transport-independent canonical Research message framing.

A separately authenticated channel must carry these bytes. No network listener,
credential handling or native task mutation lives here.
"""
import logging

from penny.qc.common import canonical_bytes
from penny.qc.ollama_transport import strict_json
from penny.runtime.research_exchange import execute_request, make_request, validate_response

logger = logging.getLogger(__name__)


def wire_limit(byte_budget):
    # JSON escapes ASCII controls to as many as six bytes per input byte.
    # Bound the entire envelope independently of the decoded content budget.
    return 6 * byte_budget + 4096


def decode_frame(raw, limit):
    if type(raw) is not bytes or not 0 < len(raw) <= limit:
        raise ValueError("Research wire frame exceeds limit or is empty")
    value = strict_json(raw)
    if canonical_bytes(value) != raw:
        raise ValueError("Research wire frame is not canonical")
    return value


def handle_frame(executor, raw):
    """Called by a trusted target transport after peer authentication."""
    try:
        request = decode_frame(raw, wire_limit(executor.config.max_prompt_bytes))
        response = canonical_bytes(execute_request(executor, request))
        if len(response) > wire_limit(request["max_result_bytes"]):
            raise ValueError("Research response envelope exceeds limit")
        return response
    except Exception as exc:
        logger.warning("Research target frame refused (%s)", type(exc).__name__)
        raise


def exchange(config, prompt, *, max_result_bytes, send):
    """Caller supplies an authenticated, bounded request/response channel.

    Never retry automatically: a timeout cannot prove the target did not run.
    """
    try:
        request = make_request(config, prompt, max_result_bytes=max_result_bytes)
        limit = wire_limit(max_result_bytes)
        raw = send(canonical_bytes(request), max_response_bytes=limit,
                   timeout=config.timeout_seconds+15)
        return validate_response(config, request, decode_frame(raw, limit))
    except Exception as exc:
        logger.warning("Research exchange refused (%s)", type(exc).__name__)
        raise
