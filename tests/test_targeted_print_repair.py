"""Regression tests for selective rendering without GPU or service access."""
from contextlib import nullcontext
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts.repair_print_draft import repair_plan, repair, copy_candidate
from scripts.verify_print_candidates import expected_candidates


class TargetedRepairTests(unittest.TestCase):
    def setUp(self):
        self.job = {"assets": [{"id": "a"}, {"id": "b"}, {"id": "c"}],
                    "layout": {"pages": [{"panels": [{"asset": k}]} for k in "abc"]}}
        self.report = {"variants_per_asset": 1, "checkpoint": "sdxl",
                       "job_sha256": "job", "candidates": []}

    def test_only_requested_slots(self):
        combined, scheduled = repair_plan(self.job, self.report, ["c", "a"])
        self.assertEqual(combined, ["a", "c"])
        self.assertEqual(scheduled, [(0, "a"), (2, "c")])
        self.assertEqual(expected_candidates(self.job, {**self.report, "alternate_assets": combined}),
                         [("a", 1, 722002), ("a", 2, 722003), ("b", 1, 722004),
                          ("c", 1, 722006), ("c", 2, 722007)])

    def test_invalid_requests(self):
        for keys in ([], ["unknown"], ["a", "a"], [True], "a"):
            with self.subTest(keys=keys), self.assertRaises(ValueError):
                repair_plan(self.job, self.report, keys)

    def test_prior_alternate_not_regenerated(self):
        self.report["alternate_assets"] = ["a"]
        self.assertEqual(repair_plan(self.job, self.report, ["b"]), (["a", "b"], [(1, "b")]))
        with self.assertRaises(ValueError):
            repair_plan(self.job, self.report, ["a"])

    def test_malformed_alternate_inventory(self):
        for extras in (["b", "a"], ["a", "a"], ["z"], "a"):
            with self.subTest(extras=extras), self.assertRaises(ValueError):
                expected_candidates(self.job, {**self.report, "alternate_assets": extras})
        with self.assertRaises(ValueError):
            expected_candidates(self.job, {"variants_per_asset": 2, "alternate_assets": ["a"]})

    def test_changed_source_refused(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source"
            source.mkdir()
            (source / "a-1.png").write_bytes(b"changed")
            with self.assertRaises(ValueError):
                copy_candidate(source, root, {"file": "a-1.png", "sha256": sha256(b"original").hexdigest()})
            self.assertFalse((root / "a-1.png").exists())

    def test_repair_preserves_original_and_renders_once(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            source, dest = root / "source", root / "revision"
            source.mkdir()
            for key in "abc":
                raw = key.encode()
                name = f"{key}-1.png"
                (source / name).write_bytes(raw)
                self.report["candidates"].append({"asset": key, "file": name,
                                                  "sha256": sha256(raw).hexdigest()})
            original = json.dumps(self.report).encode()
            (source / "report.json").write_bytes(original)
            digest = sha256(original).hexdigest()
            alternate = {"asset": "b", "file": "b-2.png", "sha256": sha256(b"new").hexdigest()}
            def render(*args):
                (args[6] / alternate["file"]).write_bytes(b"new")
                return alternate
            def verify_fixture(jobs, kind, directory):
                path = Path(directory) / "report.json"
                return {"report_sha256": sha256(path.read_bytes()).hexdigest(), "integrity_pass": True}
            with patch("scripts.repair_print_draft.load_job", return_value=(self.job, "job")), \
                    patch("scripts.repair_print_draft.verify", side_effect=verify_fixture), \
                    patch("scripts.repair_print_draft.worker_slot", return_value=nullcontext()), \
                    patch("scripts.repair_print_draft.require_idle"), \
                    patch("scripts.repair_print_draft.request", return_value={
                        "CheckpointLoaderSimple": {"input": {"required": {"ckpt_name": [["sdxl"]]}}}}), \
                    patch("scripts.repair_print_draft.render_candidate", side_effect=render) as renderer:
                result = repair("jobs", "coloring_book", source, dest, ["b"], source_sha256=digest)
                self.assertEqual(result["rendered_alternates"], 1)
                self.assertEqual(result["reused_candidates"], 3)
                renderer.assert_called_once()
                self.assertEqual(renderer.call_args.args[4:6], (1, 2))
            self.assertEqual((source / "report.json").read_bytes(), original)
            self.assertEqual((dest / "a-1.png").read_bytes(), b"a")
            report = json.loads((dest / "report.json").read_text())
            self.assertEqual([r["file"] for r in report["candidates"]],
                             ["a-1.png", "b-1.png", "b-2.png", "c-1.png"])
            self.assertEqual(report["source_report_sha256"], digest)
            self.assertFalse(report["creative_approved"])

    def test_stale_revision_no_render(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            with patch("scripts.repair_print_draft.load_job", return_value=(self.job, "job")), \
                    patch("scripts.repair_print_draft.verify", return_value={"report_sha256": "current"}), \
                    patch("scripts.repair_print_draft.read_record", return_value=(self.report, "current")), \
                    patch("scripts.repair_print_draft.render_candidate") as renderer:
                with self.assertRaises(ValueError):
                    repair("jobs", "comic_book", root, root / "new", ["a"], source_sha256="old")
                renderer.assert_not_called()
                self.assertFalse((root / "new").exists())
