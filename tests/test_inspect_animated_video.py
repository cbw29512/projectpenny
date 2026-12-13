"""Long-form landscape inspection regressions without external executables."""
import copy
import unittest
from scripts.inspect_animated_video import validate
from scripts.inspect_private_video import cues

RAW = b"1\n00:00:00,000 --> 00:04:00,000\nFirst\n\n2\n00:04:00,000 --> 00:08:00,000\nSecond\n"
STORY = {"scenes": [{"narration": "First"}, {"narration": "Second"}]}
PROBE = {"format": {"duration": "480"}, "streams": [
    {"codec_type": "video", "codec_name": "h264", "width": 1920,
     "height": 1080, "duration": "480"},
    {"codec_type": "audio", "codec_name": "aac", "duration": "480"}]}


class LandscapeInspectionTests(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(validate(PROBE, RAW, STORY)["captions"], 2)

    def test_bad_captions(self):
        for raw in (RAW.replace(b"Second", b"Other"),
                    RAW.replace(b"04:00,000 -->", b"04:01,000 -->"),
                    RAW.replace(b"08:00,000", b"07:58,000")):
            with self.assertRaises(ValueError):
                validate(PROBE, raw, STORY)

    def test_bad_streams(self):
        for key, value in (("width", 1080), ("duration", "470"),
                           ("codec_name", "hevc")):
            probe = copy.deepcopy(PROBE)
            probe["streams"][0][key] = value
            with self.assertRaises(ValueError):
                validate(probe, RAW, STORY)
        probe = copy.deepcopy(PROBE)
        probe["format"]["duration"] = "nan"
        with self.assertRaises(ValueError):
            validate(probe, RAW, STORY)

    def test_long_caption_limit_does_not_change_short_default(self):
        from scripts.local_narration_captions import stamp, RATE
        raw = "\n".join(f"{i+1}\n{stamp(i*RATE)} --> {stamp((i+1)*RATE)}\nLine\n"
                        for i in range(143)).encode()
        self.assertEqual(len(cues(raw, max_cues=3000)), 143)
        with self.assertRaises(ValueError):
            cues(raw)
