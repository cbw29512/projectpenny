"""Test the lean draft bridge without submitting a model or ComfyUI job."""
from contextlib import nullcontext
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts.verify_print_candidates import expected_candidates
from scripts.run_print_draft import prepare, finish


class LeanDraftTests(unittest.TestCase):
    def test_legacy_and_lean_seeds(self):
        job = {"assets": [{"id": "a"}, {"id": "b"}]}
        legacy = expected_candidates(job, {})
        self.assertEqual(legacy, [("a", 1, 722002), ("a", 2, 722003),
                                  ("b", 1, 722004), ("b", 2, 722005)])
        self.assertEqual(expected_candidates(job, {"variants_per_asset": 1}),
                         [legacy[0], legacy[2]])

    def test_invalid_count(self):
        for count in (0, 3, True, "1", None):
            with self.subTest(count=count), self.assertRaises(ValueError):
                expected_candidates({"assets": []}, {"variants_per_asset": count})

    def test_new_draft_one_candidate(self):
        with TemporaryDirectory() as temp, patch("scripts.run_print_draft.load_job"), \
                patch("scripts.run_print_draft.worker_slot", return_value=nullcontext()), \
                patch("scripts.run_print_draft.require_idle") as idle, \
                patch("scripts.run_print_draft.generate") as render, \
                patch("scripts.run_print_draft.verify", return_value={"integrity_pass": True}):
            root = Path(temp) / "art"
            result = prepare("jobs", "coloring_book", "sdxl", root)
            idle.assert_called_once()
            render.assert_called_once_with("jobs", "coloring_book", "sdxl", root, variants=1)
            self.assertFalse(result["reused"])

    def test_reuse_complete_draft(self):
        with TemporaryDirectory() as temp, patch("scripts.run_print_draft.load_job"), \
                patch("scripts.run_print_draft.generate") as render, \
                patch("scripts.run_print_draft.verify", return_value={"integrity_pass": True}) as verify:
            root = Path(temp)
            (root / "report.json").write_text(json.dumps({"checkpoint": "sdxl", "variants_per_asset": 1}))
            self.assertTrue(prepare("jobs", "comic_book", "sdxl", root)["reused"])
            verify.assert_called_once()
            render.assert_not_called()

    def test_partial_draft_not_resubmitted(self):
        with TemporaryDirectory() as temp, patch("scripts.run_print_draft.load_job"), \
                patch("scripts.run_print_draft.generate") as render:
            with self.assertRaises(FileNotFoundError):
                prepare("jobs", "comic_book", "sdxl", temp)
            render.assert_not_called()

    def test_different_checkpoint_refused(self):
        with TemporaryDirectory() as temp, patch("scripts.run_print_draft.load_job"), \
                patch("scripts.run_print_draft.generate") as render:
            (Path(temp) / "report.json").write_text(json.dumps({"checkpoint": "other"}))
            with self.assertRaises(ValueError):
                prepare("jobs", "comic_book", "sdxl", temp)
            render.assert_not_called()

    def test_draft_export_never_approves(self):
        produced = {"pdf_sha256": "test", "pages": 3, "resolution_gate_pass": False}
        with TemporaryDirectory() as temp, patch("scripts.run_print_draft.verify"), \
                patch("scripts.run_print_draft.select"), \
                patch("scripts.run_print_draft.export", return_value=produced), \
                patch("scripts.run_print_draft.inspect") as inspect:
            root = Path(temp) / "draft"
            result = finish("jobs", "coloring_book", "art", "choices", root)
            self.assertEqual(result["independent_inspection"], "not_run")
            self.assertIsNone(result["geometry_and_render_pass"])
            self.assertFalse(result["print_ready"])
            self.assertFalse(result["owner_approved"])
            inspect.assert_not_called()
            self.assertEqual(json.loads((root / "delivery.json").read_text()), result)

    def test_inspection_mismatch_refused(self):
        with TemporaryDirectory() as temp, patch("scripts.run_print_draft.verify"), \
                patch("scripts.run_print_draft.select"), \
                patch("scripts.run_print_draft.export", return_value={"pdf_sha256": "one"}), \
                patch("scripts.run_print_draft.inspect", return_value={"pdf_sha256": "two"}):
            root = Path(temp) / "draft"
            with self.assertRaises(ValueError):
                finish("jobs", "comic_book", "art", "choices", root, binary_dir="/tools")
            self.assertFalse((root / "delivery.json").exists())
