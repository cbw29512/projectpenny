"""One authenticated Research request per target invocation.

The caller must provide the separately provisioned role channel and enforce
its execution deadline. No listener, scheduler, shell tools or board access.
"""
import logging

from penny.runtime.research_wire import handle_frame, wire_limit, decode_frame
from penny.runtime.research_capture import REQUEST, REQUEST_LIMIT, capture_frame

logger = logging.getLogger(__name__)


def serve_once(executor, reader, writer, *, allowed_sources=None):
    """Read one EOF-delimited bounded request; emit one complete response."""
    try:
        limit = wire_limit(executor.config.max_prompt_bytes)
        if allowed_sources is not None:
            limit = max(limit, REQUEST_LIMIT)
        raw = reader.read(limit+1)
        if type(raw) is not bytes or not 0 < len(raw) <= limit:
            raise ValueError("Research target request exceeds byte budget")
        if allowed_sources is None:
            response = handle_frame(executor, raw)
        else:
            request = decode_frame(raw, limit)
            if isinstance(request, dict) and request.get("schema") == REQUEST:
                if len(raw) > REQUEST_LIMIT:
                    raise ValueError("Capture request exceeds wire budget")
                response = capture_frame(request, allowed_sources)
            else:
                response = handle_frame(executor, raw)
        # Do not write any partial successful frame before inference and all
        # validation have finished. The caller verifies the complete reply.
        written = writer.write(response)
        if written != len(response):
            raise RuntimeError("Incomplete Research target response write")
        writer.flush()
    except Exception as exc:
        logger.warning("Research target request stopped (%s)", type(exc).__name__)
        raise
