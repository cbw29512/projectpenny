"""Offline timeline and loudness parsing regression tests."""
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from scripts.master_opening_voice import analysis
from scripts.opening_edit_contract import timeline

PLAN = Path(__file__).resolve().parents[1] / "examples/faceless/truth_day_opening_shots.json"


class OpeningAssemblyTests(TestCase):
    def test_loudness_json_and_silence(self):
        data = dict(input_i="-22.3", input_tp="-3.0", input_lra="2.0",
                    input_thresh="-32.1", target_offset="0.1")
        self.assertEqual(analysis("log\n" + json.dumps(data))["input_i"], -22.3)
        data["input_i"] = "-inf"
        with self.assertRaises(ValueError):
            analysis(json.dumps(data))

    def test_edit_exact_coverage_and_no_stretch(self):
        shots = json.loads(PLAN.read_text())["shots"][:5]
        rows = [{"shot": s["id"], "start_frame": 0, "frames": n}
                for s, n in zip(shots, (85, 70, 100, 121, 74))]
        data = {"schema": "penny.opening-edit/v1",
                "plan_sha256": sha256(PLAN.read_bytes()).hexdigest(), "shots": rows}
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "edit.json"
            path.write_text(json.dumps(data))
            self.assertEqual(timeline(PLAN, path, 450), rows)
            with self.assertRaises(ValueError):
                timeline(PLAN, path, 451)
            rows[3]["start_frame"] = 1
            path.write_text(json.dumps(data))
            with self.assertRaises(ValueError):
                timeline(PLAN, path, 450)
            rows[3]["start_frame"] = 0
            rows.reverse()
            path.write_text(json.dumps(data))
            with self.assertRaises(ValueError):
                timeline(PLAN, path, 450)
