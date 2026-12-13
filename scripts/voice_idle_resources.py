"""Release only idle ComfyUI caches before guarded voice synthesis."""
import logging
from time import sleep

from scripts.local_comfy_client import request
from scripts.mlx_resident_monitor import sample,AdmissionDeferred

logger=logging.getLogger(__name__)


def reclaim(digest, *, observe=sample, transport=request, pause=sleep):
    """Caller must hold the existing shared MacBook worker slot.

    Do not unload Ollama, interrupt prompts, restart services or reset the
    baseline of an already running workload. Require a quiet memory window
    before starting a new one.
    """
    try:
        before=observe(digest,131072)
        queue=transport("/queue")
        if queue["queue_running"] or queue["queue_pending"]:
            raise AdmissionDeferred("ComfyUI is not idle")
        # /free has an empty HTTP success body on the installed backend.
        transport("/free",{"unload_models":True,"free_memory":True},binary=True)
        logger.info("Idle ComfyUI cache release requested; before=%s",before)
        previous=None
        stable=0
        for index in range(13):
            row=observe(digest,131072)
            logger.info("Voice admission observation %d: %s",index+1,row)
            # Require three observations with adequate estimated headroom
            # and no material ongoing swap growth before starting inference.
            if row["free_percent"]>=25:
                if previous is not None and row["swap_used_bytes"]<=previous["swap_used_bytes"]+64*1024**2:
                    stable+=1
                else:
                    stable=1
            else:
                stable=0
            if stable>=3:
                return {"before":before,"after":row,"observations":index+1}
            previous=row
            if index<12:
                pause(10)
        raise AdmissionDeferred("Idle memory did not settle before voice synthesis")
    except AdmissionDeferred:
        logger.warning("Voice admission deferred without consuming a render attempt")
        raise
    except Exception:
        logger.exception("Idle resource reclamation refused")
        raise
