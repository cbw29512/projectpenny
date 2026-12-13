"""Owner-approved exclusive voice phase; restore exact Penny after synthesis."""
from contextlib import contextmanager
import json
import logging
import os
from pathlib import Path
import re
from time import sleep

from penny.qc.macbook_admission import worker_slot
from penny.qc.ollama_transport import local_request
from scripts.local_visual_observer import model_preflight
from scripts.mlx_resident_monitor import memory_sample,AdmissionDeferred
from scripts.remux_timed_subtitles import checked_bytes
from scripts.voice_idle_resources import reclaim

logger=logging.getLogger(__name__)
MODEL="penny:latest"
CONTEXT=131072


def inventory(digest):
    try:
        if not re.fullmatch(r"[0-9a-f]{64}",digest):
            raise ValueError("Full exact model digest required")
        tags=local_request("/api/tags",timeout=15,max_response_bytes=262144)
        matches=[r for r in tags["models"] if r["name"]==MODEL]
        if len(matches)!=1 or matches[0]["digest"]!=digest:
            raise ValueError("Installed Penny identity changed")
        rows=local_request("/api/ps",timeout=15,max_response_bytes=262144)["models"]
        if rows and (len(rows)!=1 or rows[0]["name"]!=MODEL or rows[0]["digest"]!=digest
                     or rows[0]["context_length"]!=CONTEXT):
            raise ValueError("Unexpected resident model or context; refuse mutation")
        return rows
    except Exception:
        logger.exception("Exclusive voice model inventory refused")
        raise


def allocation(digest,keep_alive):
    """Use only the already allowed loopback chat endpoint, no generation."""
    try:
        if keep_alive not in (0,-1):
            raise ValueError("Unsupported allocation request")
        inventory(digest)
        reply=local_request("/api/chat",{"model":MODEL,"messages":[],"stream":False,
                           "keep_alive":keep_alive,"options":{"num_ctx":CONTEXT}},
                           timeout=600,max_response_bytes=262144)
        if reply.get("done") is not True or reply.get("model")!=MODEL:
            raise ValueError("Unexpected model allocation reply")
    except Exception:
        logger.exception("Model allocation request failed")
        raise


def exclusive_sample(digest,context):
    try:
        if context!=CONTEXT or inventory(digest):
            raise ValueError("Unexpected Ollama allocation during exclusive voice synthesis")
        return memory_sample()
    except Exception:
        logger.exception("Exclusive narration resource observation refused")
        raise


def restore(digest,marker):
    try:
        if not inventory(digest):
            allocation(digest,-1)
        model_preflight(digest,model=MODEL,resident_context=CONTEXT)
        marker.unlink()
        logger.info("Penny restored: exact digest, context and persistent residency verified")
    except Exception:
        logger.exception("Penny restoration failed; preserve recovery marker and stop")
        raise


@contextmanager
def voice_phase(output,digest):
    """Hold the existing admission slot for the entire batch, not each scene.

    No dispatch-policy change. Noncooperating Ollama clients must be idle.
    A marker written before unloading enables explicit recovery after a hard
    process interruption; never remove it until restoration is verified.
    """
    root=Path(output).resolve()
    marker=root/"penny-restore-required.json"
    state={"schema":"penny.voice-allocation/v1","model":MODEL,
           "model_digest":digest,"context":CONTEXT,"keep_alive":-1}
    try:
        with worker_slot("penny"):
            root.mkdir(mode=0o700,exist_ok=True)
            if marker.exists() or marker.is_symlink():
                if json.loads(checked_bytes(marker,4096))!=state:
                    raise ValueError("Unrecognized restoration marker")
                restore(digest,marker)
            model_preflight(digest,model=MODEL,resident_context=CONTEXT)
            memory_sample()  # require idle ComfyUI before mutation
            fd=os.open(marker,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
            with os.fdopen(fd,"w") as stream:
                json.dump(state,stream)
                stream.flush()
                os.fsync(stream.fileno())
            try:
                allocation(digest,0)
                for attempt in range(13):
                    if not inventory(digest):
                        break
                    if attempt==12:
                        raise AdmissionDeferred("Penny allocation did not release")
                    sleep(5)
                resources=reclaim(digest,observe=exclusive_sample)
                logger.info("Exclusive narration admitted: %s",resources)
                yield resources
            finally:
                restore(digest,marker)
    except Exception:
        logger.exception("Exclusive narration phase stopped")
        raise
