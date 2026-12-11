"""Prepared video tests prevent silent first-image-only output or mismatched speech."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
import wave

from scripts.prepared_video_contract import preflight


class PreparedVideoTests(TestCase):
    def test_exact_script_duration_and_coverage(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            with wave.open(str(root/"narration.wav"),"wb") as out:
                out.setparams((1,2,8000,0,"NONE","not compressed"))
                out.writeframes(b"\x00\x00"*(8000*19))
            script=root/"script.json"
            script.write_text(json.dumps(["First line.","Second line."]))
            srt=root/"captions.srt"
            srt.write_text("1\n00:00:00,000 --> 00:00:19,000\nFirst line.\nSecond line.\n")
            paths=[]
            for index in range(5):
                path=root/f"{index}.png"
                path.write_bytes(b"fixture")
                paths.append(str(path))
            result=preflight(script,root,paths)
            self.assertEqual(result["clip_seconds"],4)
            self.assertEqual(result["image_count"],5)
            with self.assertRaises(ValueError):
                preflight(script,root,paths+paths)
            srt.write_text(srt.read_text().replace("Second","Wrong"))
            with self.assertRaises(ValueError):
                preflight(script,root,paths)

    def test_integer_timing_cannot_skip_last_asset(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            with wave.open(str(root/"narration.wav"),"wb") as out:
                out.setparams((1,2,8000,0,"NONE","not compressed"))
                out.writeframes(b"\x00\x00"*(8000*16))
            script=root/"script.json"
            script.write_text(json.dumps(["Fixture."]))
            (root/"captions.srt").write_text("1\n00:00:00,000 --> 00:00:16,000\nFixture.\n")
            paths=[]
            for index in range(5):
                path=root/f"{index}.png"
                path.write_bytes(b"fixture")
                paths.append(str(path))
            with self.assertRaisesRegex(ValueError,"omit"):
                preflight(script,root,paths)
