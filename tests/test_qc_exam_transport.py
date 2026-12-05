"""Strict telemetry allowlist and staging regressions."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from penny.qc.exam_transport import validate_qc_exam, read_qc_exam
from scripts.qc_telemetry_patch import patch


class ExamTransportTests(unittest.TestCase):
    def setUp(self):
        self.row = {"schema": "penny-qc-exam/v1",
                    "run_id": "12345678-1234-4123-8123-123456789abc",
                    "state": "running", "sampled_at": 90, "started_at": 80,
                    "case_count": 24, "completed": 3, "correct": 2, "valid": 3,
                    "grounded": 3, "critical_accepts": 0, "current_case": "sem-004"}

    def test_valid_and_stale_preserve_source_timestamp(self):
        self.assertEqual(validate_qc_exam(self.row, 100), self.row)
        self.assertEqual(validate_qc_exam(self.row, 1000)["sampled_at"], 90)

    def test_bad_fields_and_counts_rejected(self):
        for extra in ({"private": "secret"}, {"correct": 5}, {"valid": True},
                      {"current_case": "prompt"}, {"sampled_at": 105},
                      {"critical_accepts": 2}, {"state": "completed"}):
            self.assertIsNone(validate_qc_exam({**self.row, **extra}, 100))

    def test_completed_and_aborted(self):
        for state, completed in (("completed", 24), ("aborted", 3)):
            row = {**self.row, "state": state, "completed": completed, "current_case": None}
            self.assertEqual(validate_qc_exam(row, 100), row)

    def test_bounded_checkpoint_read(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "qc.json"
            self.assertIsNone(read_qc_exam(path, 100))
            path.write_text(json.dumps(self.row))
            self.assertEqual(read_qc_exam(path, 100), self.row)
            path.write_text("x" * 4097)
            self.assertIsNone(read_qc_exam(path, 100))

    def test_patch_stages_all_three_components(self):
        exporter = ('from production_transport import validate_production\n'
                    'def main():\n'
                    '        payload = json.dumps(snapshot, allow_nan=False)\n'
                    '        if len(payload) > 10:\n            pass\n'
                    '        print(payload)\n')
        collector = ('from production_transport import validate_production\n'
                     'def retrieve():\n    return {\n'
                     '        "production": validate_production(data.get("production"), now),\n    }\n')
        api = ('from .production_transport import validate_production\n'
               'def snapshot():\n        return {\n            "events": events,\n        }\n')
        for kind, source in (("exporter", exporter), ("collector", collector), ("api", api)):
            updated = patch(kind, source)
            compile(updated, "<staged>", "exec")
            self.assertIn("qc_exam", updated)
            with self.assertRaises(ValueError):
                patch(kind, updated)

    def test_missing_anchor_rejected(self):
        with self.assertRaises(ValueError):
            patch("collector", "def retrieve(): pass")
