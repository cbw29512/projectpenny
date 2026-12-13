"""Caption timing regression tests; independent of platform FFmpeg."""
import unittest
from scripts.inspect_private_video import cues, compare

SRT = b"1\n00:00:00,000 --> 00:00:01,200\nFirst\n\n2\n00:00:01,200 --> 00:00:02,000\nSecond\n"


class PreviewCaptionTests(unittest.TestCase):
    def test_matching_and_mux_rounding(self):
        self.assertEqual(compare(SRT, SRT, 2000), 2)
        adjusted = SRT.replace(b"01,200", b"01,201")
        self.assertEqual(compare(SRT, adjusted, 2000), 2)

    def test_changed_text_timing_or_duration_rejected(self):
        for actual in (SRT.replace(b"Second", b"Other"),
                       SRT.replace(b"01,200", b"01,210")):
            with self.assertRaises(ValueError):
                compare(SRT, actual, 2000)
        with self.assertRaises(ValueError):
            compare(SRT, SRT, 1900)

    def test_overlap_and_bad_sequence(self):
        for raw in (SRT.replace(b"01,200 --> 00:00:02", b"01,100 --> 00:00:02"),
                    SRT.replace(b"\n2\n", b"\n3\n"), b""):
            with self.assertRaises(ValueError):
                cues(raw)
