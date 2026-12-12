"""Single bounded browser exchange for a protected Linux runner.

The trusted launcher must establish containment before invoking this adapter.
Request data cannot choose an executable, filesystem path or namespace.
"""
import base64
from hashlib import sha256
import logging

from .browser_ssh import MAX_HTML, MAX_REPLY
from .common import canonical_bytes, exact_object, digest
from .ollama_transport import strict_json

logger=logging.getLogger(__name__)
MAX_REQUEST=4*((MAX_HTML+2)//3)+1024


def serve_browser_once(reader,writer,*,runner,runtime_revision=None):
    """Decode one exact request, execute once and write one complete reply."""
    try:
        raw=reader.read(MAX_REQUEST+1)
        if type(raw) is not bytes or not 0<len(raw)<=MAX_REQUEST:
            raise ValueError("Browser request exceeds bound")
        frame=strict_json(raw.decode("utf-8",errors="strict"))
        versioned=isinstance(frame,dict) and frame.get("schema")=="penny.browser-exchange/v2"
        exact_object(frame, ("schema","mode","artifact_sha256","html")
                     + (("runtime_revision",) if versioned else ()), "browser request")
        if versioned:
            expected_revision=digest(frame["runtime_revision"],"approved runtime",lengths=(40,))
            if runtime_revision!=expected_revision:
                raise ValueError("Installed browser runtime revision differs")
        if (canonical_bytes(frame)!=raw or frame["schema"] not in
                ("penny.browser-exchange/v1","penny.browser-exchange/v2")
                or frame["mode"] not in ("functional","layout")
                or type(frame["html"]) is not str):
            raise ValueError("Invalid browser exchange frame")
        expected=digest(frame["artifact_sha256"],"candidate digest")
        html=base64.b64decode(frame["html"],validate=True)
        if (not 0<len(html)<=MAX_HTML or sha256(html).hexdigest()!=expected
                or base64.b64encode(html).decode("ascii")!=frame["html"]):
            raise ValueError("Candidate bytes differ from request")
        result=runner(html,mode=frame["mode"])
        if (type(result) is not dict or result.get("schema")!="penny.profit-browser-trial/v1"
                or result.get("artifact_sha256")!=expected or result.get("mode")!=frame["mode"]
                or result.get("network_namespace_verified") is not True
                or result.get("physical_browser_trial") is not True
                or any(result.get(k) is not False for k in ("native_review_receipt",
                    "product_accepted","untrusted_product_isolation_verified"))):
            raise ValueError("Unexpected browser result scope or identity")
        # Versioned native replies retain the root-protected runtime identity.
        if versioned:
            result={**result,"runtime_revision":runtime_revision}
        response=canonical_bytes(result)
        if not 0<len(response)<=MAX_REPLY:
            raise ValueError("Browser response exceeds bound")
        if writer.write(response)!=len(response):
            raise RuntimeError("Incomplete browser response")
        writer.flush()
    except Exception as exc:
        logger.warning("Browser target exchange stopped (%s)",type(exc).__name__)
        raise
