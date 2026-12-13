"""Deliver one independently accepted product through the existing owner SSH route.

Called by an owner-controlled sync invocation, not by Penny or a new scheduler.
Reuse exact Good export and NAS importer; no board mutation or external release.
"""
import argparse
import logging
import os
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from penny.runtime.research_pipe import exchange_pipe
from penny.qc.ollama_transport import strict_json
from scripts.import_accepted_product import MAX_BUNDLE, receive
from penny.qc.nas_delivery_receipt import from_export
from penny.qc.common import canonical_bytes,canonical_sha256

logger = logging.getLogger(__name__)
MAC = "chriswilson@192.168.50.59"
TASK_PATTERN = r"t_[a-f0-9]{8}"


def deliver(task_id, *, root, python, exporter, identity, known_hosts,
            exchange=exchange_pipe, importer=receive, if_ready=False, acknowledge=False):
    """One authenticated pull, exact digest verification, atomic idempotent copy."""
    try:
        if not re.fullmatch(TASK_PATTERN, task_id):
            raise ValueError("Invalid approved product task")
        for value in (python, exporter):
            if not re.fullmatch(r"/[A-Za-z0-9_./-]+", str(value)):
                raise ValueError("Explicit safe path to approved MacBook runtime required")
        if not root.is_absolute() or root.resolve(strict=True)!=root or not root.is_dir():
            raise ValueError("Canonical existing NAS Good root required")
        for path in (identity, known_hosts):
            if (not path.is_absolute() or path.resolve(strict=True)!=path
                    or not path.is_file() or path.stat().st_uid!=os.getuid()):
                raise ValueError("Protected owner SSH configuration required")
        if identity.stat().st_mode&0o077:
            raise ValueError("Owner SSH identity is not private")
        # Fixed host and fixed export command; task IDs cannot inject shell text.
        cmd = ["/usr/bin/ssh", "-T", "-F", "/dev/null", "-i", str(identity),
               "-o", "BatchMode=yes", "-o", "IdentitiesOnly=yes",
               "-o", "IdentityAgent=none", "-o", "StrictHostKeyChecking=yes",
               "-o", "UserKnownHostsFile="+str(known_hosts),
               "-o", "GlobalKnownHostsFile=/dev/null",
               "-o", "ClearAllForwardings=yes", "-o", "ForwardAgent=no",
               "-o", "ForwardX11=no", "-o", "UpdateHostKeys=no",
               "-o", "PermitLocalCommand=no", "-o", "ConnectTimeout=5",
               "-o", "ConnectionAttempts=1", MAC, str(python), "-I", "-B",
               str(exporter), "--task-id", task_id]
        if type(acknowledge) is not bool:
            raise ValueError("Invalid acknowledgement option")
        if type(if_ready) is not bool:
            raise ValueError("Invalid readiness option")
        if if_ready:
            cmd.append("--if-ready")
        # The existing bounded transport drains stderr, caps response bytes
        # during transfer and requires a successful complete process exit.
        raw = exchange(cmd, b"\n", max_response_bytes=MAX_BUNDLE, timeout=60)
        if not 0 < len(raw) <= MAX_BUNDLE:
            raise ValueError("Accepted export exceeds transfer limit")
        row = strict_json(raw)
        if isinstance(row, dict) and row.get("schema") == "penny.owner-good-pending/v1":
            if not if_ready or row != {"schema":"penny.owner-good-pending/v1", "task_id":task_id}:
                raise ValueError("Unexpected pending product identity")
            return None
        target = importer(root, row, task_id)
        # Reuse the importer's existing full inventory and byte readback.
        if importer(root, row, task_id) != target:
            raise ValueError("Accepted product readback destination differs")
        if acknowledge:
            ack=from_export(row)
            # Same pinned owner SSH connection and exact exporter. Only after
            # the second complete NAS readback succeeds do we report delivery.
            ack_cmd=[arg for arg in cmd if arg!="--if-ready"]+["--record-delivery"]
            response=strict_json(exchange(ack_cmd,canonical_bytes(ack)+b"\n",
                                          max_response_bytes=4096,timeout=60))
            expected={"schema":"penny.nas-delivery-recorded/v1","task_id":task_id,
                      "delivery_sha256":canonical_sha256(ack)}
            if response!=expected:
                raise ValueError("Remote delivery receipt differs")
        return target
    except Exception as exc:
        logger.warning("Accepted product delivery refused (%s)", type(exc).__name__)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task-id", required=True)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--python", required=True)
    parser.add_argument("--exporter", required=True)
    parser.add_argument("--identity", type=Path, required=True)
    parser.add_argument("--known-hosts", type=Path, required=True)
    args = parser.parse_args()
    try:
        os.umask(0o077)
        print(deliver(args.task_id, root=args.root, python=args.python,
                      exporter=args.exporter, identity=args.identity,
                      known_hosts=args.known_hosts))
        return 0
    except Exception:
        return 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
