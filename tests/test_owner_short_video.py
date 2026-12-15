"""Owner short-video planning uses existing prepared-media checks."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import wave

from scripts.run_owner_short_video import plan, fingerprint, execute, copy_exact


class OwnerVideoTests(TestCase):
    def fixture(self, root):
        script = root/"script.json"
        script.write_text(json.dumps(["A new day.", "The garden grows."]))
        with wave.open(str(root/"narration.wav"), "wb") as wav:
            wav.setparams((1,2,8000,0,"NONE","not compressed"))
            wav.writeframes(b"\0\0"*(8000*12))
        (root/"captions.srt").write_text(
            "1\n00:00:00,000 --> 00:00:06,000\nA new day.\n\n"
            "2\n00:00:06,000 --> 00:00:12,000\nThe garden grows.\n")
        images = [root/"first.png", root/"second.png"]
        for path in images:
            path.write_bytes(path.name.encode())
        return script, images

    def test_ordered_plan_and_changed_source(self):
        with TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            script, images = self.fixture(root)
            row = plan(script, root, images)
            self.assertEqual(row["timing"]["clip_seconds"], 6)
            self.assertEqual(row["motion"], "image_pan_zoom")
            self.assertFalse(row["owner_approved"])
            self.assertFalse(row["publication_authorized"])
            self.assertEqual(fingerprint(row), fingerprint(plan(script, root, images)))
            self.assertNotEqual(fingerprint(row), fingerprint(plan(script, root, images[::-1])))
            script.write_text(json.dumps(["Wrong words."]))
            with self.assertRaises(ValueError):
                plan(script, root, images)

    def test_duplicate_bytes_and_bad_plan_hash_refused(self):
        with TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            script, images = self.fixture(root)
            row = plan(script, root, images)
            with patch("scripts.run_owner_short_video.worker_slot") as lock:
                with self.assertRaises(ValueError):
                    execute(row, "0"*64, root/"output")
                lock.assert_not_called()
            self.assertFalse((root/"output").exists())
            images[1].write_bytes(images[0].read_bytes())
            with self.assertRaises(ValueError):
                plan(script, root, images)

    def test_source_change_cannot_enter_staging(self):
        with TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            script, images = self.fixture(root)
            row = plan(script, root, images)
            script.write_text("changed")
            with self.assertRaises(ValueError):
                copy_exact(row["script"], "script", root/"staged.json")
            self.assertFalse((root/"staged.json").exists())
