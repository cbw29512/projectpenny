"""Voice design routes only original profiles and no reference voices."""
import unittest
from scripts.audition_original_voice import command, PROFILES


class OriginalVoiceTests(unittest.TestCase):
    def test_each_candidate_has_distinct_instruction(self):
        self.assertEqual(len(set(PROFILES.values())), 3)
        for profile, instruction in PROFILES.items():
            args = command("/model", "Original test.", profile, "/output")
            self.assertEqual(args[args.index("--instruct") + 1], instruction)
            self.assertEqual(args[args.index("--text") + 1], "Original test.")
            self.assertNotIn("--voice", args)
            self.assertNotIn("--ref_audio", args)
            self.assertNotIn("--ref_text", args)

    def test_unknown_or_empty_input_refused(self):
        for text, profile in (("test", "unknown"), (" ", "storyteller")):
            with self.assertRaises(ValueError):
                command("/model", text, profile, "/output")
