"""One authenticated Research request per target invocation.

The caller must provide the separately provisioned role channel and enforce
its execution deadline. No listener, scheduler, shell tools or board access.
"""
import logging

from penny.runtime.research_wire import handle_frame, wire_limit

logger = logging.getLogger(__name__)


def serve_once(executor, reader, writer):
    """Read one EOF-delimited bounded request; emit one complete response."""
    try:
        limit = wire_limit(executor.config.max_prompt_bytes)
        raw = reader.read(limit+1)
        if type(raw) is not bytes or not 0 < len(raw) <= limit:
            raise ValueError("Research target request exceeds byte budget")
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
