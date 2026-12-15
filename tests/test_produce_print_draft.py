"""Verify the combined print pipeline without starting GPU workloads."""
from contextlib import ExitStack
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from scripts.produce_print_draft import produce


class PrintProductionTests(TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "production"
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        fixtures = {
            "load_job": ({"layout": {"pages": [{}], "style": "line art", "trim_width_mils": 8500,
                                      "trim_height_mils": 11000, "margin_mils": 500}}, "job"),
            "preflight": {"pillow": "fixture", "reportlab": "fixture"},
            "prepare": {"report_sha256": "r1", "candidates": [{"asset": "a"}]},
            "review": self.decision("r1"),
            "repair": {"report_sha256": "r2", "rendered_alternates": 1},
            "finish": {"pdf": "export/interior.pdf", "pdf_sha256": "pdf",
                       "pages": 1, "resolution_gate_pass": False,
                       "independent_inspection": "not_run", "geometry_and_render_pass": None},
        }
        self.mocks = {name: self.stack.enter_context(
            patch("scripts.produce_print_draft." + name, return_value=value))
            for name, value in fixtures.items()}

    @staticmethod
    def decision(report_hash, repair=None, blocked=None):
        return {"report_sha256": report_hash, "repair_assets": repair or [],
                "blocked_assets": blocked or [],
                "choices_file": None if repair or blocked else "choices.json"}

    def run_production(self):
        return produce("jobs", "coloring_book", "sdxl", self.root, model_digest="a"*64)

    def test_direct_export_without_repair(self):
        result = self.run_production()
        self.assertEqual(result["state"], "awaiting_owner")
        self.assertEqual(result["pdf"], "draft/export/interior.pdf")
        self.assertFalse(result["print_ready"])
        self.assertFalse(result["owner_approved"])
        self.assertEqual(result["alternate_renders"], 0)
        self.mocks["repair"].assert_not_called()
        self.mocks["finish"].assert_called_once()
        self.assertEqual(json.loads((self.root / "result.json").read_text()), result)

    def test_repair_only_rejected_assets_then_reuse_prior_review(self):
        self.mocks["review"].side_effect = [
            self.decision("r1", repair=["a"]), self.decision("r2")]
        result = self.run_production()
        self.assertEqual(result["state"], "awaiting_owner")
        self.assertEqual(result["alternate_renders"], 1)
        self.mocks["repair"].assert_called_once_with(
            "jobs", "coloring_book", self.root / "artwork-1", self.root / "artwork-2",
            ["a"], source_sha256="r1", review_dir=self.root / "review-1", model_digest="a"*64)
        self.assertEqual(self.mocks["review"].call_args.kwargs["prior_review"], self.root / "review-1")
        self.assertEqual(self.mocks["finish"].call_args.args[2], self.root / "artwork-2")

    def test_uncertain_first_review_blocks_export(self):
        self.mocks["review"].return_value = self.decision("r1", blocked=["a"])
        self.assertEqual(self.run_production()["state"], "blocked")
        self.mocks["finish"].assert_not_called()
        self.mocks["repair"].assert_not_called()

    def test_exhausted_alternate_blocks_export(self):
        self.mocks["review"].side_effect = [
            self.decision("r1", repair=["a"]), self.decision("r2", blocked=["a"])]
        result = self.run_production()
        self.assertEqual(result["state"], "blocked")
        self.assertEqual(result["blocked_assets"], ["a"])
        self.mocks["repair"].assert_called_once()
        self.mocks["finish"].assert_not_called()

    def test_mismatched_report_never_exports(self):
        self.mocks["review"].return_value = self.decision("wrong")
        with self.assertRaises(ValueError):
            self.run_production()
        self.mocks["finish"].assert_not_called()

    def test_preflight_failure_never_renders(self):
        self.mocks["preflight"].side_effect = RuntimeError("busy")
        with self.assertRaises(RuntimeError):
            self.run_production()
        self.mocks["prepare"].assert_not_called()
        self.assertFalse(self.root.exists())

    def test_existing_revision_not_overwritten(self):
        self.root.mkdir()
        with self.assertRaises(FileExistsError):
            self.run_production()
        self.mocks["prepare"].assert_not_called()

    def test_learning_records_actual_rework_without_owner_grade(self):
        initial = {**self.decision("r1", repair=["a"]), "reviewed_assets": 1, "reused_assets": 0}
        corrected = {**self.decision("r2"), "reviewed_assets": 1, "reused_assets": 0}
        self.mocks["review"].side_effect = [initial, corrected]
        result = self.run_production()
        learning = result["learning"]
        self.assertEqual(learning["initial_rejected_assets"], ["a"])
        self.assertEqual(learning["first_pass_selected_assets"], 0)
        self.assertEqual(learning["repeat_review_calls_avoided"], 0)
        self.assertEqual(learning["technical_outcome"], "awaiting_owner")
        self.assertEqual(learning["owner_quality_outcome"], "unknown")
        self.assertFalse(result["owner_approved"])
