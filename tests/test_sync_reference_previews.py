"""Preview delivery is separate from production, approval and accepted products."""
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from scripts.export_reference_previews import export
from scripts.sync_reference_previews import publish

NAME = "anchor-only-20261215T141852Z"
IMAGE = b"\xff\xd8fixture\xff\xd9"


def fixture(root, name=NAME):
    path = root/name
    path.mkdir()
    trial = json.dumps({"schema": "penny.print-reference-trial/v1",
                        "asset": "water-line"}).encode()
    (path/"trial.json").write_bytes(trial)
    (path/"preview.jpg").write_bytes(IMAGE)
    (path/"result.json").write_text(json.dumps({
        "schema": "penny.print-reference-result/v1", "asset": "water-line",
        "trial_sha256": sha256(trial).hexdigest(), "preview_sha256": sha256(IMAGE).hexdigest(),
        "state": "awaiting_owner", "owner_approved": False, "publication_authorized": False}))
    return path


class PreviewSyncTests(TestCase):
    def test_complete_only_and_idempotent(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            source, dest = root/"source", root/"dest"
            source.mkdir()
            dest.mkdir()
            fixture(source)
            (source/"anchor-only-20261215T141853Z").mkdir()
            batch = export(source, [])
            self.assertEqual(len(batch["previews"]), 1)
            row = publish(dest, batch)
            path = dest/f"FLUX-{NAME}.jpg"
            self.assertEqual(row["delivered"], [path.name])
            self.assertEqual(path.read_bytes(), IMAGE)
            self.assertEqual(path.stat().st_mode & 0o777, 0o644)
            self.assertEqual(publish(dest, batch), row)
            self.assertEqual(export(source, [NAME])["previews"], [])

    def test_corrupt_source_refused(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            path = fixture(root)
            (path/"preview.jpg").write_bytes(b"changed")
            row = export(root, [])
            self.assertEqual(row["previews"], [])
            self.assertEqual(row["refused"], [NAME])

    def test_no_overwrite_and_tamper_refusal(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            source, dest = root/"source", root/"dest"
            source.mkdir()
            dest.mkdir()
            fixture(source)
            batch = export(source, [])
            path = dest/f"FLUX-{NAME}.jpg"
            path.write_bytes(b"earlier file")
            with self.assertRaises(ValueError):
                publish(dest, batch)
            self.assertEqual(path.read_bytes(), b"earlier file")
            batch["previews"][0]["sha256"] = "a"*64
            with self.assertRaises(ValueError):
                publish(dest, batch)
            self.assertEqual(list(dest.iterdir()), [path])
