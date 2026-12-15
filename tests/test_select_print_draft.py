"""Draft choices are not owner approval; bind every choice to actual evidence."""
import unittest
from unittest.mock import patch
from tempfile import TemporaryDirectory
from pathlib import Path
from scripts.select_print_draft import build_selection, select


class DraftSelectionTests(unittest.TestCase):
    def setUp(self):
        self.evidence = {"integrity_pass": True, "job_sha256": "job",
                         "report_sha256": "report", "candidates": [
                             {"asset": "a", "sha256": "a1"},
                             {"asset": "a", "sha256": "a2"},
                             {"asset": "b", "sha256": "b1"},
                             {"asset": "b", "sha256": "b2"}]}
        self.choices = {"schema": "penny.print-draft-choices/v1",
                        "job_sha256": "job", "report_sha256": "report",
                        "choices": [{"asset": "b", "sha256": "b2"},
                                    {"asset": "a", "sha256": "a1"}]}

    def test_compiler_order(self):
        result = build_selection(self.evidence, self.choices)
        self.assertEqual(result["assets"], [{"asset": "a", "sha256": "a1"},
                                            {"asset": "b", "sha256": "b2"}])
        self.assertNotIn("approved", result)

    def test_stale_report(self):
        self.choices["report_sha256"] = "changed"
        with self.assertRaises(ValueError):
            build_selection(self.evidence, self.choices)

    def test_cross_asset_hash(self):
        self.choices["choices"][0]["sha256"] = "a2"
        with self.assertRaises(ValueError):
            build_selection(self.evidence, self.choices)

    def test_missing_choice(self):
        self.choices["choices"].pop()
        with self.assertRaises(ValueError):
            build_selection(self.evidence, self.choices)

    def test_duplicate_choice(self):
        self.choices["choices"][1] = self.choices["choices"][0]
        with self.assertRaises(ValueError):
            build_selection(self.evidence, self.choices)

    def test_failed_integrity(self):
        self.evidence["integrity_pass"] = False
        with self.assertRaises(ValueError):
            build_selection(self.evidence, self.choices)

    def test_no_overwrite(self):
        with TemporaryDirectory() as root:
            path = Path(root) / "selection.json"
            path.write_text("previous")
            with patch("scripts.select_print_draft.verify", return_value=self.evidence), \
                    patch("scripts.select_print_draft.read_record", return_value=(self.choices, "x")):
                with self.assertRaises(FileExistsError):
                    select("jobs", "coloring_book", "art", "choices", path)
            self.assertEqual(path.read_text(), "previous")


if __name__ == "__main__":
    unittest.main()
