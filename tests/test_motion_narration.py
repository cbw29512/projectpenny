"""Motion assembly never silently loops footage or truncates narration."""
import json
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import wave

from scripts.assemble_motion_narration import plan, timing, execute
from scripts.run_owner_short_video import fingerprint
from test_motion_preview_sync import fixture, NAME


class MotionNarrationTests(TestCase):
    def test_duration_gate(self):
        result = {"frames":97, "fps":24}
        self.assertEqual(timing(result, {"audio_seconds":4, "caption_count":1})["frames"],97)
        for seconds in (3, 4.1):
            with self.assertRaises(ValueError):
                timing(result, {"audio_seconds":seconds, "caption_count":1})

    def test_bound_plan_and_no_render_before_authorization(self):
        with TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            fixture(root)
            folder = root/NAME
            path = folder/"result.json"
            result = json.loads(path.read_bytes())
            result.update(frames=97, fps=24, width=448, height=576)
            path.write_text(json.dumps(result))
            script = root/"script.json"
            script.write_text(json.dumps(["The robot waters the garden."]))
            with wave.open(str(root/"narration.wav"),"wb") as wav:
                wav.setparams((1,2,8000,0,"NONE","not compressed"))
                wav.writeframes(b"\0\0"*32000)
            (root/"captions.srt").write_text("1\n00:00:00,000 --> 00:00:04,000\nThe robot waters the garden.\n")
            row = plan(folder, script, root)
            self.assertEqual(row["video_sha256"],result["video_sha256"])
            self.assertEqual(row["native_size"],[448,576])
            self.assertFalse(row["publication_authorized"])
            self.assertEqual(fingerprint(row),fingerprint(plan(folder,script,root)))
            with patch("scripts.assemble_motion_narration.worker_slot") as slot:
                with self.assertRaises(ValueError):
                    execute(row,"0"*64,root/"output")
                slot.assert_not_called()
            self.assertFalse((root/"output").exists())
            (root/"captions.srt").write_text("1\n00:00:00,000 --> 00:00:04,000\nWrong words.\n")
            with self.assertRaises(ValueError):
                plan(folder,script,root)
