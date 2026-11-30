"""Deterministic PRIVATE SVG package; commercial authorization is separate."""
import io
import json
import logging
from hashlib import sha256
from zipfile import ZipFile, ZipInfo, ZIP_STORED

from .sticker_studio import render_collection, SCHEMA

logger = logging.getLogger(__name__)


def package_collection(raw):
    try:
        result = render_collection(raw)
        if result is None:
            return None
        files = {"preview.svg": result["sheet"].encode("utf-8")}
        for i, sticker in enumerate(result["stickers"], 1):
            files[f"stickers/penny-{i:02d}.svg"] = sticker.encode("utf-8")
        manifest = {"schema": SCHEMA, "status": "private_prototype",
                    "commercial_release_authorized": False,
                    "files": [{"name": name, "sha256": sha256(data).hexdigest(),
                               "bytes": len(data)} for name, data in sorted(files.items())]}
        files["manifest.json"] = json.dumps(
            manifest, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode()
        output = io.BytesIO()
        with ZipFile(output, "w", compression=ZIP_STORED) as archive:
            for name, data in sorted(files.items()):
                # Fixed metadata, no host paths, no symlinks, no timestamps
                # or user-provided filenames in the archive.
                entry = ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
                entry.create_system = 3
                entry.external_attr = 0o100600 << 16
                archive.writestr(entry, data)
        content = output.getvalue()
        return {"content": content, "sha256": sha256(content).hexdigest(),
                "manifest": manifest, "commercial_release_authorized": False}
    except Exception as exc:
        logger.error("Studio package refused (%s)", type(exc).__name__)
        raise
