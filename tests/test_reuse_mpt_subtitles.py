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


    def test_zero_duration_observed_phrase_joins_next(self):
        from scripts.caption_timing import normalize
        raw=(b"1\n00:00:01,480 --> 00:00:03,520\nLeo asks the barista how she is doing\n\n"
             b"2\n00:00:04,100 --> 00:00:04,100\nNormally\n\n"
             b"3\n00:00:04,220 --> 00:00:05,040\nshe would say fine\n")
        script="Leo asks the barista how she is doing. Normally she would say fine."
        with self.assertRaises(ValueError):
            validate(raw,script,6000)
        fixed=normalize(raw)
        self.assertEqual(validate(fixed,script,6000)[1],(4100,5040,"Normally she would say fine"))
        self.assertEqual(normalize(fixed),fixed)
        with self.assertRaises(ValueError):
            validate(fixed,script+" Missing words.",6000)
        with self.assertRaises(ValueError):
            normalize(raw.replace(b"04,220",b"03,220"))
        with self.assertRaises(ValueError):
            normalize(raw.replace(b"04,220",b"04,900"))

    def test_timing_recovery_archives_once_and_preserves_original(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from scripts.caption_recovery import archive_timing_failure
        raw=(b"1\n00:00:00,000 --> 00:00:01,000\nFirst\n\n"
             b"2\n00:00:01,200 --> 00:00:01,200\nNormally\n\n"
             b"3\n00:00:01,300 --> 00:00:02,000\nwe agree\n")
        with TemporaryDirectory() as tmp:
            root=Path(tmp)/"scene-03"
            root.mkdir()
            (root/"transcribed.srt").write_bytes(raw)
            with self.assertRaises(ValueError):
                archive_timing_failure(root,"different",2000)
            archive=archive_timing_failure(root,"First Normally we agree",2000)
            self.assertEqual((archive/"transcribed.srt").read_bytes(),raw)
            root.mkdir()
            (root/"transcribed.srt").write_bytes(raw)
            with self.assertRaises(ValueError):
                archive_timing_failure(root,"First Normally we agree",2000)
