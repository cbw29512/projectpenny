"""Offline identity and command tests; physical quality requires listening."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from scripts.qualify_storyteller import command, verify_reference, REFERENCE_SHA


class StorytellerTests(TestCase):
    def test_reference_and_transcript_are_separate_from_new_text(self):
        args = command("/model", "/reference.wav", "Original.", "New.", "/output")
        for flag, value in (("--ref_audio", "/reference.wav"),
                            ("--ref_text", "Original."), ("--text", "New.")):
            self.assertEqual(args[args.index(flag) + 1], value)
        self.assertNotIn("--voice", args)

    def test_identity_and_transcript_fail_closed(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "script.txt"
            path.write_text("Original.")
            with patch("scripts.qualify_storyteller.measure",
                       return_value={"sha256": REFERENCE_SHA}):
                verify_reference(Path("reference.wav"), path, "Original.")
                with self.assertRaises(ValueError):
                    verify_reference(Path("reference.wav"), path, "Changed.")
            with patch("scripts.qualify_storyteller.measure",
                       return_value={"sha256": "wrong"}):
                with self.assertRaises(ValueError):
                    verify_reference(Path("reference.wav"), path, "Original.")
