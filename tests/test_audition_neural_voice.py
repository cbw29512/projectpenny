"""Offline PCM checks for the neural voice audition."""
from array import array
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import wave

from scripts.audition_neural_voice import measure, RATE


class AuditionTests(unittest.TestCase):
    def test_signal_and_negative_controls(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "sample.wav"
            for amplitude, seconds, valid in ((2000, 4, True), (0, 4, False),
                                               (32767, 4, False), (2000, 1, False)):
                with wave.open(str(path), "wb") as out:
                    out.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
                    out.writeframes(array("h", [amplitude, -amplitude] *
                                          (seconds * RATE // 2)).tobytes())
                if valid:
                    result = measure(path)
                    self.assertEqual(result["seconds"], 4)
                    self.assertEqual(result["peak"], amplitude)
                    self.assertEqual(len(result["sha256"]), 64)
                else:
                    with self.assertRaises(ValueError):
                        measure(path)
