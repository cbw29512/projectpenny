"""Owner-host resource observation for a bounded, co-resident MLX trial."""
import logging
import os
import re
import signal
import subprocess
from time import monotonic,sleep,time

from scripts.local_visual_observer import model_preflight
from scripts.local_comfy_client import request

logger=logging.getLogger(__name__)


def parse_memory(pressure,swap):
    """Record macOS estimates, not exact available unified memory."""
    try:
        free=re.search(r"System-wide memory free percentage:\s*(\d+)%",pressure)
        used=re.search(r"\bused\s*=\s*([\d.]+)([KMG])",swap)
        if free is None or used is None or not 0<=int(free[1])<=100:
            raise ValueError("Unrecognized memory observation")
        return {"free_percent":int(free[1]),"swap_used_bytes":round(float(used[1])*1024**(
            {"K":1,"M":2,"G":3}[used[2]]))}
    except Exception:
        logger.exception("macOS memory observation refused")
        raise


def sample(digest,context):
    try:
        model_preflight(digest,model="penny:latest",resident_context=context)
        return memory_sample()
    except Exception:
        logger.exception("Co-resident resource check failed")
        raise


def memory_sample():
    """Shared physical resource probe; caller verifies model allocation."""
    try:
        queue=request("/queue")
        if queue["queue_running"] or queue["queue_pending"]:
            raise ValueError("Competing ComfyUI workload")
        pressure=subprocess.check_output(["/usr/bin/memory_pressure","-Q"],text=True,timeout=10)
        swap=subprocess.check_output(["/usr/sbin/sysctl","-n","vm.swapusage"],text=True,timeout=5)
        return {"sampled_at":time(),**parse_memory(pressure,swap)}
    except Exception:
        logger.exception("Physical resource check failed")
        raise


class MemoryBudgetExceeded(ValueError):
    """Observed resource limit, not an inference or transport error."""


def guard(row,baseline):
    try:
        if row["free_percent"]<10 or row["swap_used_bytes"]-baseline["swap_used_bytes"]>1024**3:
            raise MemoryBudgetExceeded("Trial memory safety threshold exceeded: "
                f"free={row['free_percent']}%, swap_delta={row['swap_used_bytes']-baseline['swap_used_bytes']} bytes")
    except Exception:
        logger.exception("Stop image trial, preserve resident Penny")
        raise



class AdmissionDeferred(RuntimeError):
    """No renderer launched: temporary initial memory shortage."""


def wait_for_headroom(observe, *, retries=12, pause=sleep):
    """Bounded admission polling; never relax the runtime guard."""
    try:
        for index in range(retries+1):
            row=observe()
            if row["free_percent"]>=25:
                return row
            logger.info("MLX admission deferred: free estimate %s%%; check %s/%s",
                        row["free_percent"],index+1,retries+1)
            if index<retries:
                pause(10)
        raise AdmissionDeferred("Initial memory headroom remains below 25%")
    except AdmissionDeferred:
        logger.warning("No MLX render launched; return to scheduler")
        raise
    except Exception:
        logger.exception("MLX admission observation failed")
        raise


def supervised(command,*,env,log,record,observe,prepare=None,settle_after_exit=False):
    """Stop only this trial process group on failure; no Ollama mutation."""
    proc=None
    try:
        baseline=wait_for_headroom(observe)
        guard(baseline,baseline)
        # Stage durable render evidence only after admission. A deferred job
        # leaves no ambiguous partial-render directory.
        if prepare is not None:
            prepare()
        record(baseline)
        with log.open("xb") as stream:
            proc=subprocess.Popen(command,env=env,stdin=subprocess.DEVNULL,
                stdout=stream,stderr=subprocess.STDOUT,start_new_session=True)
            deadline=monotonic()+3600
            while proc.poll() is None:
                if monotonic()>deadline:
                    raise TimeoutError("MLX trial exceeded one-hour limit")
                row=observe()
                record(row)
                guard(row,baseline)
                sleep(5)
            if proc.returncode!=0:
                raise RuntimeError("MLX renderer failed; inspect renderer.log")
        # Child already exited successfully. Allow OS reclamation without
        # changing the original baseline or any safety threshold.
        for index in range(13 if settle_after_exit else 1):
            row=observe()
            record(row)
            try:
                guard(row,baseline)
                break
            except MemoryBudgetExceeded:
                if not settle_after_exit or index==12:
                    raise
                logger.warning("Completed subprocess: waiting for memory to settle")
                sleep(10)
    except AdmissionDeferred:
        logger.info("Co-resident render deferred before launch")
        raise
    except Exception:
        logger.exception("Co-resident render stopped")
        raise
    finally:
        if proc is not None and proc.poll() is None:
            os.killpg(proc.pid,signal.SIGTERM)
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid,signal.SIGKILL)
                proc.wait(timeout=10)
