"""Offline learning tests using private run fixtures, no inference or new store."""
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from scripts.print_feedback import capture, load_run, read_feedback
from scripts.print_learning import collect, encode, scope


class PrintLearningTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "run"
        self.root.mkdir(mode=0o700)
        self.job = {"layout": {"style": "line art", "trim_width_mils": 8500,
                               "trim_height_mils": 11000, "margin_mils": 500}}
        self.profile = scope(self.job, "coloring_book", "sdxl", "model", {"pillow": "v1"})
        assignment = {"schema": "penny.print-production/v1", "job_sha256": "old",
                      "learning_scope": self.profile}
        self.result = {"schema": "penny.print-production-result/v1", "job_sha256": "old",
                       "state": "awaiting_owner", "owner_approved": False,
                       "pdf": "draft/export/interior.pdf", "pdf_sha256": sha256(b"draft").hexdigest(),
                       "alternate_renders": 1, "elapsed_seconds": 10,
                       "learning": {**self.profile, "technical_outcome": "awaiting_owner",
                                    "owner_quality_outcome": "unknown", "first_pass_selected_assets": 2,
                                    "initial_rejected_assets": ["a"], "initial_uncertain_assets": []}}
        self.pdf = self.root / self.result["pdf"]
        self.pdf.parent.mkdir(parents=True)
        self.pdf.write_bytes(b"draft")
        (self.root / "assignment.json").write_text(json.dumps(assignment))
        (self.root / "result.json").write_text(json.dumps(self.result))

    def save(self, note="Use larger open coloring regions."):
        return capture(self.root, pdf_sha256=self.result["pdf_sha256"],
                       decision="changes_requested", note=note)

    def test_feedback_retrieved_with_technical_outcome(self):
        self.save()
        lessons = collect([self.root], self.profile, "new")
        self.assertEqual(lessons[0]["initial_rejected_count"], 1)
        self.assertEqual(lessons[0]["reported_owner_feedback"]["note"],
                         "Use larger open coloring regions.")
        self.assertEqual(lessons[0]["technical_outcome"], "awaiting_owner")
        self.assertFalse(json.loads((self.root / "result.json").read_text())["owner_approved"])

    def test_unknown_without_feedback(self):
        self.assertIsNone(collect([self.root], self.profile, "new")[0]["reported_owner_feedback"])

    def test_feedback_cannot_overwrite(self):
        self.save()
        with self.assertRaises(RuntimeError):
            self.save("Different note.")

    def test_wrong_pdf_and_changed_bytes_rejected(self):
        with self.assertRaises(ValueError):
            capture(self.root, pdf_sha256="wrong", decision="accepted", note="Nice")
        self.save()
        self.pdf.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            collect([self.root], self.profile, "new")

    def test_reject_incompatible_and_same_job(self):
        with self.assertRaises(ValueError):
            collect([self.root], {**self.profile, "checkpoint": "other"}, "new")
        with self.assertRaises(ValueError):
            collect([self.root], self.profile, "old")
        with self.assertRaises(ValueError):
            collect([self.root, self.root], self.profile, "new")

    def test_blocked_technical_result_is_not_quality_grade(self):
        self.result["state"] = "blocked"
        self.result["learning"]["technical_outcome"] = "blocked"
        (self.root / "result.json").write_text(json.dumps(self.result))
        with self.assertRaises(ValueError):
            self.save()
        lesson = collect([self.root], self.profile, "new")[0]
        self.assertEqual(lesson["technical_outcome"], "blocked")
        self.assertIsNone(lesson["reported_owner_feedback"])

    def test_context_cap_and_private_root(self):
        with self.assertRaises(ValueError):
            encode([{"note": "x" * 5000}])
        self.root.chmod(0o755)
        with self.assertRaises(ValueError):
            collect([self.root], self.profile, "new")
