"""Bounded subprocess stream transport; no shell execution or automatic retry."""
import logging
import os
import selectors
import subprocess
from time import monotonic

logger = logging.getLogger(__name__)
STDERR_LIMIT = 8192
# Only fixed endpoint diagnostics are exposed. Arbitrary SSH banners, paths,
# model text, credentials and injected log lines must not be relayed.
SAFE_STAGES = frozenset((
    "Research endpoint stopped", "Research target request stopped",
    "Research target frame refused", "Research target exchange stopped",
    "Research inference refused", "QC Ollama transport failed",
    "Research inference stage request-budget refused",
    "Research inference stage pre-inference-residency refused",
    "Research inference stage model-call refused",
    "Research inference stage completion refused",
    "Research inference stage output-token-limit refused",
    "Research inference stage message-token-validation refused",
    "Research inference stage result-byte-budget refused",
    "Research inference stage post-inference-residency refused",
    *("Calculator Node stage "+stage+" refused" for stage in (
        "frame", "input", "imports", "imports-kernel", "imports-config",
        "imports-gateway", "imports-tools", "task", "node", "launch", "scope",
        "backend", "confinement", "denial", "suite", "cleanup", "response")),
    "Calculator Node executor stopped",
))
SAFE_ERRORS = frozenset(("ValueError", "RuntimeError", "TimeoutError",
    "BlockingIOError", "HTTPError", "URLError", "KeyError", "TypeError",
    "OSError", "PermissionError", "FileNotFoundError", "ConnectionRefusedError",
    "ImportError", "ModuleNotFoundError", "AttributeError"))


def safe_diagnostics(raw):
    """Return a finite vocabulary of known exception categories, not raw stderr."""
    found = []
    for line in raw.decode("utf-8", errors="replace").splitlines():
        for stage in SAFE_STAGES:
            for error in SAFE_ERRORS:
                marker = f"{stage} ({error})"
                if line in (marker, "ERROR:root:"+marker,
                            "ERROR:penny.qc.calculator_suite_execution:"+marker):
                    if marker not in found:
                        found.append(marker)
    return "; ".join(found) if found else "no recognized endpoint diagnostic"



def exchange_pipe(command, raw, *, max_response_bytes, timeout, env=None, cwd=None):
    """Drain all three pipes concurrently, refuse oversized or incomplete replies."""
    process = None
    try:
        if (type(raw) is not bytes or not raw
                or type(max_response_bytes) is not int or max_response_bytes <= 0
                or type(timeout) is not int or not 1 <= timeout <= 330):
            raise ValueError("Invalid bounded stream arguments")
        deadline = monotonic()+timeout
        process = subprocess.Popen(command, stdin=subprocess.PIPE,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   bufsize=0, **({"env":env} if env is not None else {}),
                                   **({"cwd":cwd} if cwd is not None else {}))
        response = bytearray()
        diagnostics = bytearray()
        diagnostic_tail = bytearray()
        offset = 0
        with selectors.DefaultSelector() as selector:
            for stream, event in ((process.stdin, selectors.EVENT_WRITE),
                                  (process.stdout, selectors.EVENT_READ),
                                  (process.stderr, selectors.EVENT_READ)):
                os.set_blocking(stream.fileno(), False)
                selector.register(stream, event)
            while selector.get_map():
                remaining = deadline-monotonic()
                if remaining <= 0:
                    raise TimeoutError("Research stream deadline exceeded")
                ready = selector.select(remaining)
                if not ready:
                    raise TimeoutError("Research stream deadline exceeded")
                for key, event in ready:
                    stream = key.fileobj
                    if event == selectors.EVENT_WRITE:
                        try:
                            count = os.write(stream.fileno(), raw[offset:offset+65536])
                        except BlockingIOError:
                            continue
                        if count <= 0:
                            raise RuntimeError("Research stream write failed")
                        offset += count
                        if offset == len(raw):
                            selector.unregister(stream)
                            stream.close()
                    else:
                        try:
                            limit = (65536 if stream is process.stderr else
                                     min(65536, max_response_bytes-len(response)+1))
                            chunk = os.read(stream.fileno(), limit)
                        except BlockingIOError:
                            continue
                        if not chunk:
                            selector.unregister(stream)
                            stream.close()
                        elif stream is process.stderr:
                            # Continue draining after the retention cap; never
                            # let a noisy child deadlock the response pipe.
                            diagnostics.extend(chunk[:max(0, STDERR_LIMIT-len(diagnostics))])
                            diagnostic_tail.extend(chunk)
                            del diagnostic_tail[:-STDERR_LIMIT]
                        else:
                            response.extend(chunk)
                            if len(response) > max_response_bytes:
                                raise ValueError("Research stream reply exceeds limit")
        remaining = deadline-monotonic()
        if remaining <= 0:
            raise TimeoutError("Research process deadline exceeded")
        status = process.wait(timeout=remaining)
        if status != 0:
            raise RuntimeError(f"Research target returned failure: exit={status}; "
                               + safe_diagnostics(bytes(diagnostics)+b"\n"+bytes(diagnostic_tail)))
        if offset != len(raw) or not response:
            raise RuntimeError("Incomplete Research stream exchange")
        return bytes(response)
    except Exception as exc:
        if type(exc) is RuntimeError and str(exc).startswith("Research target returned failure:"):
            # This message was constructed above from a fixed vocabulary.
            logger.warning("%s", exc)
        else:
            logger.warning("Research stream stopped (%s)", type(exc).__name__)
        raise
    finally:
        if process is not None:
            # Never leave a local transport process running after refusal.
            # A local disconnect alone does not prove remote inference stopped.
            if process.poll() is None:
                process.kill()
            process.wait()
            for stream in (process.stdin, process.stdout, process.stderr):
                if stream is not None and not stream.closed:
                    stream.close()
