"""Read-only Linux compute inventory. No inference, subprocesses or network."""
import logging
import re
from pathlib import Path

logger = logging.getLogger(__name__)


def parse_meminfo(raw):
    """Linux reports these values in KiB; preserve unknown fields as null."""
    try:
        if type(raw) is not str or len(raw)>65536:
            raise ValueError("invalid memory inventory")
        values={}
        for line in raw.splitlines():
            match=re.fullmatch(r"(MemTotal|MemAvailable|SwapTotal|SwapFree):\s+(\d+)\s+kB",line)
            if match:
                key,value=match.groups()
                if key in values:
                    raise ValueError("duplicate memory measurement")
                values[key]=int(value)*1024
        total,available=values.get("MemTotal"),values.get("MemAvailable")
        swap,free=values.get("SwapTotal"),values.get("SwapFree")
        if total is not None and available is not None and available>total:
            raise ValueError("invalid available memory")
        if swap is not None and free is not None and free>swap:
            raise ValueError("invalid free swap")
        return dict(memory_total_bytes=total,memory_available_bytes=available,
                    swap_total_bytes=swap,swap_free_bytes=free)
    except Exception as exc:
        logger.error("Memory measurement rejected (%s)",type(exc).__name__)
        raise


def inventory():
    """Bounded local OS read; no claim about GPU or model quality."""
    try:
        with Path("/proc/meminfo").open(encoding="ascii") as stream:
            memory=parse_meminfo(stream.read(65537))
        return dict(memory,source="linux_proc_meminfo",gpu_verified=False,
                    model_quality_verified=False,upgrade_recommended=False)
    except Exception as exc:
        logger.error("Compute inventory unavailable (%s)",type(exc).__name__)
        raise


if __name__=="__main__":
    import json
    try:
        print(json.dumps(inventory(),sort_keys=True))
    except Exception:
        raise SystemExit(1)
