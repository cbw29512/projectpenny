"""Motion preview delivery and exact render reuse, without video inference."""
import json
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from scripts.export_motion_previews import export
from scripts.sync_motion_previews import publish
from scripts.reuse_ltx_motion import reusable

NAME = "ltx-garden-motion-20261215T164210Z"
OTHER = "ltx-garden-motion-20261215T163552Z"
CLIP = b"\x00\x00\x00\x18ftypfixture"
SOURCE = b"source fixture"


def fixture(root, name=NAME, clip=CLIP):
    path = root/name
    path.mkdir()
    trial = {"schema": "penny.ltx-motion-trial/v1",
             "source_sha256": sha256(SOURCE).hexdigest(), "model": "fixture",
             "command": ["generate", "--image", str(path/"source.png"),
                         "--output", str(path/"candidate.mp4"), "--seed", "42"],
             "owner_approved": False, "publication_authorized": False}
    raw = json.dumps(trial).encode()
    (path/"trial.json").write_bytes(raw)
    (path/"source.png").write_bytes(SOURCE)
    (path/"candidate.mp4").write_bytes(clip)
    (path/"result.json").write_text(json.dumps({"schema": "penny.ltx-motion-result/v1",
        "trial_sha256": sha256(raw).hexdigest(), "video_sha256": sha256(clip).hexdigest(),
        "state": "awaiting_owner", "full_decode": True, "owner_approved": False,
        "publication_authorized": False}))
    return trial


class MotionDeliveryTests(TestCase):
    def test_duplicate_clips_delivered_once(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            source, dest = root/"source", root/"dest"
            source.mkdir()
            dest.mkdir()
            fixture(source)
            fixture(source, OTHER)
            batch = export(source, [])
            self.assertEqual(len(batch["previews"]), 1)
            result = publish(dest, batch)
            self.assertEqual(result["delivered"], ["LTX-"+sha256(CLIP).hexdigest()+".mp4"])
            self.assertEqual(publish(dest, batch), result)
            self.assertEqual(export(source, [sha256(CLIP).hexdigest()])["previews"], [])
            target = dest/result["delivered"][0]
            target.write_bytes(b"wrong")
            with self.assertRaises(ValueError):
                publish(dest, batch)
            self.assertEqual(target.read_bytes(), b"wrong")

    def test_source_change_refused(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            fixture(root)
            (root/NAME/"source.png").write_bytes(b"wrong")
            result = export(root, [])
            self.assertEqual(result["previews"], [])
            self.assertEqual(result["refused"], [NAME])

    def test_exact_reuse_and_conflict(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            expected = fixture(root)
            fixture(root, OTHER)
            found = reusable(root, expected)
            self.assertEqual(found[1]["video_sha256"], sha256(CLIP).hexdigest())
            self.assertIsNone(reusable(root, {**expected, "model": "other"}))
            fixture(root, "ltx-garden-motion-01", CLIP+b"different")
            with self.assertRaises(ValueError):
                reusable(root, expected)
