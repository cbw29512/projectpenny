"""Bounded subprocess stream transport; no shell execution or automatic retry."""
import logging
import os
import selectors
import subprocess
from time import monotonic

logger = logging.getLogger(__name__)


def exchange_pipe(command, raw, *, max_response_bytes, timeout):
    """Drain both pipes concurrently, refuse oversized or incomplete replies."""
    process = None
    try:
        if (type(raw) is not bytes or not raw
                or type(max_response_bytes) is not int or max_response_bytes <= 0
                or type(timeout) is not int or not 1 <= timeout <= 330):
            raise ValueError("Invalid bounded stream arguments")
        deadline = monotonic()+timeout
        process = subprocess.Popen(command, stdin=subprocess.PIPE,
                                   stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                   bufsize=0)
        response = bytearray()
        offset = 0
        with selectors.DefaultSelector() as selector:
            for stream, event in ((process.stdin, selectors.EVENT_WRITE),
                                  (process.stdout, selectors.EVENT_READ)):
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
                            chunk = os.read(stream.fileno(),
                                            min(65536, max_response_bytes-len(response)+1))
                        except BlockingIOError:
                            continue
                        if not chunk:
                            selector.unregister(stream)
                            stream.close()
                        else:
                            response.extend(chunk)
                            if len(response) > max_response_bytes:
                                raise ValueError("Research stream reply exceeds limit")
        remaining = deadline-monotonic()
        if remaining <= 0:
            raise TimeoutError("Research process deadline exceeded")
        if process.wait(timeout=remaining) != 0:
            raise RuntimeError("Research target returned failure")
        if offset != len(raw) or not response:
            raise RuntimeError("Incomplete Research stream exchange")
        return bytes(response)
    except Exception as exc:
        logger.warning("Research stream stopped (%s)", type(exc).__name__)
        raise
    finally:
        if process is not None:
            # Never leave a local transport process running after refusal.
            # A local disconnect alone does not prove remote inference stopped.
            if process.poll() is None:
                process.kill()
            process.wait()
            for stream in (process.stdin, process.stdout):
                if stream is not None and not stream.closed:
                    stream.close()
