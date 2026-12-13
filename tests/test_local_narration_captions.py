"""Test exact sample-derived captions without invoking any model or speech service."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import wave

from scripts.local_narration_captions import assemble, read_segments, stamp, RATE


class LocalNarrationTests(unittest.TestCase):
    def clip(self, root, name, count, rate=RATE):
        path = root / name
        with wave.open(str(path), "wb") as out:
            out.setparams((1, 2, rate, count, "NONE", "not compressed"))
            out.writeframes(b"\x00\x00" * count)
        return path

    def test_sample_boundaries_and_audio_length(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            paths = [self.clip(root, "a.wav", RATE + 17),
                     self.clip(root, "b.wav", RATE * 2 + 23)]
            result = assemble(["First line", "Second line"], paths, root)
            self.assertEqual(result["samples"], RATE * 3 + 40)
            self.assertEqual((root / "captions.srt").read_text(),
                "1\n00:00:00,000 --> 00:00:01,000\nFirst line\n\n"
                "2\n00:00:01,000 --> 00:00:03,001\nSecond line\n")
            with wave.open(str(root / "narration.wav"), "rb") as out:
                self.assertEqual(out.getnframes(), result["samples"])
            with self.assertRaises(FileExistsError):
                assemble(["First line", "Second line"], paths, root)

    def test_invalid_clip_refused_before_writing(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            clip = self.clip(root, "bad.wav", RATE, rate=16000)
            with self.assertRaises(ValueError):
                assemble(["Line"], [clip], root)
            self.assertFalse((root / "narration.wav").exists())

    def test_script_contract(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "script.json"
            for invalid in ([], ["line\nbreak"], ["x"*85], [" spaced "], {"line":"text"}):
                path.write_text(json.dumps(invalid))
                with self.assertRaises(ValueError):
                    read_segments(path)
            path.write_text(json.dumps(["Original line."]))
            self.assertEqual(read_segments(path), ["Original line."])
        self.assertEqual(stamp(RATE * 61), "00:01:01,000")
