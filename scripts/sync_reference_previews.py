"""One preview-only pass for the existing owner NAS sync service."""
import argparse
import base64
from hashlib import sha256
import json
import logging
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.export_reference_previews import NAME, MAX_PREVIEW, MAX_BATCH

logger = logging.getLogger(__name__)


def publish(root, batch):
    """Validate all incoming bytes before exposing any file; never overwrite."""
    try:
        root = Path(root)
        if not root.is_dir() or root.resolve() != root:
            raise ValueError("Require existing canonical owner Preview folder")
        if (type(batch) is not dict or batch.get("schema") != "penny.preview-batch/v1"
                or type(batch.get("previews")) is not list
                or len(batch["previews"]) > MAX_BATCH or type(batch.get("refused")) is not list):
            raise ValueError("Invalid preview batch")
        rows, seen = [], set()
        for row in batch["previews"]:
            name, digest, encoded = row["trial"], row["sha256"], row["data"]
            if (not NAME.fullmatch(name) or name in seen
                    or not re.fullmatch(r"[0-9a-f]{64}", digest)
                    or len(encoded) > 4*((MAX_PREVIEW+2)//3)):
                raise ValueError("Invalid preview entry")
            seen.add(name)
            raw = base64.b64decode(encoded, validate=True)
            if (not 0 < len(raw) <= MAX_PREVIEW or sha256(raw).hexdigest() != digest
                    or not raw.startswith(b"\xff\xd8") or not raw.endswith(b"\xff\xd9")):
                raise ValueError("Preview integrity mismatch")
            rows.append((root/f"FLUX-{name}.jpg", raw))
        delivered = []
        for path, raw in rows:
            # A temporary file is readable only after verification and fsync;
            # a hard link publishes it without overwriting an earlier revision.
            with tempfile.NamedTemporaryFile(dir=root, prefix=".preview-", delete=False) as stream:
                temp = Path(stream.name)
                try:
                    stream.write(raw)
                    stream.flush()
                    os.fsync(stream.fileno())
                    os.fchmod(stream.fileno(), 0o644)
                    try:
                        os.link(temp, path)
                    except FileExistsError:
                        if path.is_symlink() or not path.is_file() or path.read_bytes() != raw:
                            raise ValueError("Conflicting existing preview")
                    delivered.append(path.name)
                finally:
                    temp.unlink()
        return {"schema": "penny.preview-sync/v1", "delivered": delivered,
                "refused": batch["refused"]}
    except Exception:
        logger.exception("Preview publication stopped")
        raise


def transfer(root, *, transport=subprocess.run):
    try:
        root = Path(root)
        if not root.is_dir() or root.resolve() != root:
            raise ValueError("Require existing canonical owner Preview folder")
        existing = []
        for path in root.glob("FLUX-*.jpg"):
            name = path.name[5:-4]
            if NAME.fullmatch(name) and path.is_file() and not path.is_symlink():
                existing.append(name)
        if len(existing) > 1024:
            raise ValueError("Preview inventory exceeds pilot limit")
        command = ["/usr/bin/ssh", "-T", "-F", "/dev/null",
                   "-i", str(Path.home()/".ssh/penny_macbook_ed25519"),
                   "-o", "BatchMode=yes", "-o", "IdentitiesOnly=yes",
                   "-o", "StrictHostKeyChecking=yes", "-o", "ConnectTimeout=5",
                   "-o", "ClearAllForwardings=yes", "-o", "ForwardAgent=no",
                   "chriswilson@192.168.50.59",
                   "/Users/chriswilson/.local/share/penny-mflux-0.24.0/bin/python -I -B - "
                   + shlex.quote(json.dumps(existing))]
        source = Path(__file__).with_name("export_reference_previews.py").read_bytes()
        response = transport(command, input=source, stdout=subprocess.PIPE,
                             stderr=None, timeout=60, check=True)
        if len(response.stdout) > MAX_BATCH*4*((MAX_PREVIEW+2)//3)+65536:
            raise ValueError("Preview response exceeds transfer bound")
        return publish(root, json.loads(response.stdout))
    except Exception:
        logger.exception("Reference preview sync failed")
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default="/srv/nas/Penny/Preview")
    args = parser.parse_args()
    os.umask(0o077)
    logging.basicConfig(level=logging.INFO)
    result = transfer(Path(args.root))
    print(json.dumps(result, indent=2))
    raise SystemExit(1 if result["refused"] else 0)
