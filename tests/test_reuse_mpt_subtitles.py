"""No model or network required to test subtitle evidence gates."""
import unittest
from scripts.reuse_mpt_subtitles import validate

SRT=b"1\n00:00:00,000 --> 00:00:01,000\nHello world\n\n2\n00:00:01,000 --> 00:00:02,000\nIt's me\n"
class SubtitleReuseTests(unittest.TestCase):
    def test_punctuation_and_coverage(self):
        self.assertEqual(len(validate(SRT,"Hello world. It’s me!",2000)),2)
        for script in ("Hello world. It's you.","Hello world. It's me again."):
            with self.assertRaises(ValueError):
                validate(SRT,script,2000)
        with self.assertRaises(ValueError):
            validate(SRT,"Hello world. It's me.",1500)
