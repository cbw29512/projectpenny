"""Deliver unique LTX previews with the existing NAS service; no approval."""
import base64
from hashlib import sha256
import json
import logging
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.export_motion_previews import NAME, NARRATED, STORY, HASH, MAX_CLIP, MAX_BATCH, read

logger = logging.getLogger(__name__)


def publish(root, batch):
    try:
        root = Path(root)
        if not root.is_dir() or root.resolve() != root:
            raise ValueError("Require canonical existing Preview directory")
        if (batch["schema"] != "penny.motion-preview-batch/v1"
                or type(batch["previews"]) is not list or len(batch["previews"]) > MAX_BATCH
                or type(batch["refused"]) is not list):
            raise ValueError("Invalid motion batch")
        rows, seen = [], set()
        for row in batch["previews"]:
            name, digest, encoded = row["trial"], row["sha256"], row["data"]
            if (not (NAME.fullmatch(name) or NARRATED.fullmatch(name) or STORY.fullmatch(name)) or not HASH.fullmatch(digest) or digest in seen
                    or len(encoded) > 4*((MAX_CLIP+2)//3)):
                raise ValueError("Invalid motion entry")
            seen.add(digest)
            raw = base64.b64decode(encoded, validate=True)
            if not 0 < len(raw) <= MAX_CLIP or sha256(raw).hexdigest() != digest or raw[4:8] != b"ftyp":
                raise ValueError("Motion integrity mismatch")
            rows.append((root/f"LTX-{digest}.mp4", raw))
        delivered = []
        for path, raw in rows:
            with tempfile.NamedTemporaryFile(dir=root, prefix=".motion-", delete=False) as stream:
                temp = Path(stream.name)
                try:
                    stream.write(raw)
                    stream.flush()
                    os.fsync(stream.fileno())
                    os.fchmod(stream.fileno(), 0o644)
                    try:
                        os.link(temp, path)
                    except FileExistsError:
                        if read(path, MAX_CLIP) != raw:
                            raise ValueError("Conflicting motion preview")
                    delivered.append(path.name)
                finally:
                    temp.unlink()
        return {"schema": "penny.motion-preview-sync/v1", "delivered": delivered,
                "refused": batch["refused"]}
    except Exception:
        logger.exception("Motion preview publication stopped")
        raise


def transfer(root, *, transport=subprocess.run):
    try:
        root = Path(root)
        if not root.is_dir() or root.resolve() != root:
            raise ValueError("Require canonical existing Preview directory")
        existing = set()
        for path in root.glob("LTX-*.mp4"):
            if not path.is_file() or path.is_symlink():
                continue
            name = path.name[4:-4]
            if HASH.fullmatch(name) or name == "Garden-Motion-01":
                digest = sha256(read(path, MAX_CLIP)).hexdigest()
                if HASH.fullmatch(name) and digest != name:
                    raise ValueError("Existing content-addressed preview changed")
                existing.add(digest)
        if len(existing) > 1024:
            raise ValueError("Motion inventory exceeds pilot limit")
        command = ["/usr/bin/ssh", "-T", "-F", "/dev/null",
                   "-i", str(Path.home()/".ssh/penny_macbook_ed25519"),
                   "-o", "BatchMode=yes", "-o", "IdentitiesOnly=yes",
                   "-o", "StrictHostKeyChecking=yes", "-o", "ConnectTimeout=5",
                   "-o", "ClearAllForwardings=yes", "-o", "ForwardAgent=no",
                   "chriswilson@192.168.50.59",
                   "/Users/chriswilson/.local/share/penny-mflux-0.24.0/bin/python -I -B - "
                   + shlex.quote(json.dumps(sorted(existing)))]
        source = (Path(__file__).with_name("verify_story_preview.py").read_bytes() + b"\n" +
                  Path(__file__).with_name("export_motion_previews.py").read_bytes())
        response = transport(command, input=source, stdout=subprocess.PIPE,
                             stderr=None, timeout=60, check=True)
        if len(response.stdout) > MAX_BATCH*4*((MAX_CLIP+2)//3)+65536:
            raise ValueError("Motion batch exceeds transfer bound")
        return publish(root, json.loads(response.stdout))
    except Exception:
        logger.exception("Motion preview sync failed")
        raise


if __name__ == "__main__":
    os.umask(0o077)
    logging.basicConfig(level=logging.INFO)
    result = transfer(Path("/srv/nas/Penny/Preview"))
    print(json.dumps(result, indent=2))
    raise SystemExit(1 if result["refused"] else 0)
