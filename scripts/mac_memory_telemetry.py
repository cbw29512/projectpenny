"""Bounded read-only macOS memory sample; no workload or pressure changes."""
import logging
import re
import subprocess
from time import time as memory_clock

memory_log = logging.getLogger(__name__)
MEMORY_FIELDS = {"schema","sampled_at","total_bytes","wired_bytes",
                 "compressed_bytes","free_indicator_percent"}


def validate_memory(row,now):
    try:
        if type(row) is not dict or set(row)!=MEMORY_FIELDS:
            raise ValueError("Unexpected memory sample")
        if row["schema"]!="penny-mac-memory/v1":
            raise ValueError("Unexpected memory schema")
        if any(type(row[k]) is not int for k in MEMORY_FIELDS-{"schema"}):
            raise ValueError("Invalid memory counters")
        if not -2<=now-row["sampled_at"]<=45:
            raise ValueError("Stale memory sample")
        total=row["total_bytes"]
        if (not 0<total<=2**53-1 or not 0<=row["wired_bytes"]<=total
                or not 0<=row["compressed_bytes"]<=total
                or row["wired_bytes"]+row["compressed_bytes"]>total
                or not 0<=row["free_indicator_percent"]<=100):
            raise ValueError("Inconsistent memory counters")
        return dict(row)
    except Exception as exc:
        memory_log.warning("Mac memory sample unavailable (%s)",type(exc).__name__)
        return None


def parse_memory_pressure(raw,now):
    """Use the reported physical page size, not a guessed 4 KiB page size."""
    try:
        if type(raw) is not str or len(raw)>16384:
            raise ValueError("Invalid memory pressure output")
        def one(pattern):
            rows=re.findall(pattern,raw,re.M)
            if len(rows)!=1:
                raise ValueError("Missing or ambiguous memory counter")
            return rows[0]
        total,pages,size=map(int,one(
            r"^The system has (\d+) \((\d+) pages with a page size of (\d+)\)\.\s*$"))
        if size not in (4096,16384) or pages*size!=total:
            raise ValueError("Invalid physical memory geometry")
        wired=int(one(r"^Pages wired down:\s*(\d+)\.?\s*$"))
        compressed=int(one(r"^Pages used by compressor:\s*(\d+)\.?\s*$"))
        indicator=int(one(r"^System-wide memory free percentage:\s*(\d+)%\s*$"))
        return validate_memory(dict(schema="penny-mac-memory/v1",sampled_at=now,
            total_bytes=total,wired_bytes=wired*size,compressed_bytes=compressed*size,
            free_indicator_percent=indicator),now)
    except Exception as exc:
        memory_log.warning("Mac memory counters unavailable (%s)",type(exc).__name__)
        return None


def observe_mac_memory(*,run=subprocess.run,clock=memory_clock):
    """The no-argument command reports stats; never use pressure-load flags."""
    try:
        now=int(clock())
        p=run(["/usr/bin/memory_pressure"],capture_output=True,text=True,
              timeout=2,check=True,env={"PATH":"/usr/bin:/bin","LC_ALL":"C"})
        return parse_memory_pressure(p.stdout,now)
    except Exception as exc:
        memory_log.warning("Mac memory probe unavailable (%s)",type(exc).__name__)
        return None
