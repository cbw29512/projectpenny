"""Offline checks for shot graph and bounded local generation contract."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from scripts.cinematic_shot_graph import load_plan, workflow, WIDTH, HEIGHT


class CinematicShotTests(TestCase):
    def test_graph_wires_all_local_nodes_and_dimensions(self):
        plan = load_plan(Path(__file__).resolve().parents[1] /
                         "examples/faceless/truth_day_opening_shots.json")
        graph = workflow(plan, plan["shots"][0], "sdxl.safetensors", 123, "test")
        self.assertEqual(graph["4"]["inputs"]["width"], WIDTH)
        self.assertEqual(graph["4"]["inputs"]["height"], HEIGHT)
        self.assertEqual(graph["5"]["inputs"]["steps"], 40)
        self.assertEqual(graph["5"]["inputs"]["seed"], 123)
        self.assertIn(plan["character"]["description"], graph["2"]["inputs"]["text"])
        self.assertEqual(graph["7"]["inputs"]["images"], ["6", 0])
        self.assertNotIn(plan["character"]["description"],
                         workflow(plan, plan["shots"][-1], "sdxl", 124, "test")
                         ["2"]["inputs"]["text"])

    def test_duplicate_identity_rejected(self):
        plan = load_plan(Path(__file__).resolve().parents[1] /
                         "examples/faceless/truth_day_opening_shots.json")
        plan["shots"].append(plan["shots"][0])
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "plan.json"
            path.write_text(json.dumps(plan))
            with self.assertRaises(ValueError):
                load_plan(path)
