"""One bounded HTTP exchange, isolated in a child process."""
import http.client
import json
import sys

from penny.guardian.policy import identity_matches
from . import identity
from .request import MAX_WIRE_BYTES, render_request
from .sticker_format import recovery_format

MAX_RESPONSE_BYTES = 262144
MODEL = "qwen3:14b"


class OutputLimit(ValueError):
    """A completed HTTP exchange with an incomplete model answer."""


class HTTPFailure(ValueError):
    """HTTP status other than success; never retain server body."""


class IdentityMismatch(PermissionError):
    """Canonical identity verification failed before inference."""


def exchange(request: object, *, mac=False) -> str:
    # Independently check the pin in the child before opening a connection.
    if not identity_matches():
        raise IdentityMismatch("canonical identity mismatch")
    prompt = render_request(request)
    if mac:
        from .mac_route import MODEL as mac_model, verify_model
        if isinstance(request, dict) and "preferences" in request:
            raise ValueError("personal context forbidden on private Mac route")
        verify_model()
    payload = {
        "model": mac_model if mac else MODEL,
        "messages": [
            {"role": "system", "content": identity.SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
        "stream": False, "think": False, "keep_alive": -1,
        # Preserve the certified visitor budget. A larger private budget needs
        # trusted task routing; prompt text cannot grant extra compute.
        "options": {"num_ctx": 8192, "num_predict": 512},
    }
    schema = recovery_format(request)
    if schema is not None:
        # Formatting only. Fenced completion and product validators still decide
        # whether the actual result may be staged; no alternate model or tools.
        payload["format"] = schema
        payload["options"]["temperature"] = 0
        payload["options"]["num_predict"] = 512
    body = json.dumps(payload).encode("utf-8")
    # http.client performs no automatic redirects or environment proxy routing.
    conn = http.client.HTTPConnection("127.0.0.1", 21434 if mac else 11434, timeout=80)
    try:
        conn.request("POST", "/api/chat", body, {"Content-Type": "application/json"})
        response = conn.getresponse()
        if response.status != 200:
            raise HTTPFailure("inference HTTP failure")
        data = response.read(MAX_RESPONSE_BYTES + 1)
        if len(data) > MAX_RESPONSE_BYTES:
            raise ValueError("inference response too large")
        result = json.loads(data)
        if result.get("done") is True and result.get("done_reason") == "length":
            raise OutputLimit("inference output limit")
        if result.get("done") is not True or result.get("done_reason") != "stop":
            raise ValueError("inference did not finish normally")
        if mac and result.get("model") != mac_model:
            raise ValueError("unexpected Mac model")
        message = result["message"]
        if message.get("role") != "assistant" or message.get("tool_calls"):
            raise ValueError("unexpected assistant message")
        text = message.get("content")
        if not isinstance(text, str) or not text.strip() or len(text) > 16000 or "\x00" in text:
            raise ValueError("invalid assistant text")
        return text
    finally:
        conn.close()


def main(*, mac=False) -> int:
    try:
        # stdin is populated by the trusted parent; no prompt in argv or logs.
        raw = sys.stdin.buffer.read(MAX_WIRE_BYTES + 1)
        if len(raw) > MAX_WIRE_BYTES:
            raise ValueError("request too large")
        prompt = json.loads(raw)
        print(json.dumps(exchange(prompt, mac=True) if mac else exchange(prompt), ensure_ascii=True))
        return 0
    except OutputLimit:
        return 20
    except HTTPFailure:
        return 21
    except IdentityMismatch:
        return 24
    except (TimeoutError, OSError, http.client.HTTPException):
        return 22
    except (ValueError, TypeError, KeyError, AttributeError):
        return 23
    except Exception:
        # Exit codes are fixed; never disclose raw server data or prompts.
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
