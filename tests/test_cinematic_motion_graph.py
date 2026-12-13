"""Offline graph and artwork identity regression checks."""
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from scripts.cinematic_shot_graph import load_plan
from scripts.cinematic_motion_graph import workflow, preflight, FRAMES
from scripts.selected_shot_artwork import selected

PLAN = Path(__file__).resolve().parents[1] / "examples/faceless/truth_day_opening_shots.json"


class MotionTests(TestCase):
    def test_image_conditioned_motion_graph(self):
        shot = load_plan(PLAN)["shots"][0]
        graph = workflow(shot, "input.png", "test", 42)
        self.assertEqual(graph["8"]["inputs"]["start_image"], ["7", 0])
        self.assertEqual(graph["8"]["inputs"]["length"], FRAMES)
        self.assertEqual(graph["11"]["inputs"]["images"], ["10", 0])
        self.assertEqual(graph["12"]["inputs"]["video"], ["11", 0])
        self.assertIn("blinks", graph["5"]["inputs"]["text"])
        with self.assertRaises(ValueError):
            workflow(shot, "input.png", "test", -1)

    def test_preflight_missing_inputs_and_model(self):
        graph = {"1": {"class_type": "UNETLoader",
                       "inputs": {"unet_name": "selected.safetensors"}}}
        def response(choices):
            return lambda _: {"UNETLoader": {"input": {
                "required": {"unet_name": [choices]}}}}
        preflight(graph, response(["selected.safetensors"]))
        with self.assertRaises(ValueError):
            preflight(graph, response(["other.safetensors"]))

    def test_artwork_tamper_rejected_before_image_decode(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            raw = b"original"
            digest = sha256(raw).hexdigest()
            (root / "01-bedroom-1.png").write_bytes(b"changed")
            (root / "report.json").write_text(json.dumps({
                "schema": "penny.opening-artwork/v1",
                "plan_sha256": sha256(PLAN.read_bytes()).hexdigest(),
                "candidates": [{"shot": "01-bedroom", "file": "01-bedroom-1.png",
                                "sha256": digest}]}))
            with self.assertRaises(ValueError):
                selected(PLAN, root, "01-bedroom", digest)
            with self.assertRaises(ValueError):
                selected(PLAN, root, "02-phone", digest)
