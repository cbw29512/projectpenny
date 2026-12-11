"""Verify the actual reference conditioning, not merely repeated prompts."""
from pathlib import Path
from unittest import TestCase
from scripts.cinematic_shot_graph import load_plan
from scripts.character_reference_graph import workflow, MODELS

PLAN = Path(__file__).resolve().parents[1] / "examples/faceless/truth_day_opening_shots.json"


class CharacterReferenceTests(TestCase):
    def test_both_conditioning_paths_carry_identity_and_composition(self):
        plan = load_plan(PLAN)
        graph = workflow(plan, plan["shots"][2], "target.png", "anchor.png",
                         MODELS[0], 7, "trial")
        for key in ("9", "10"):
            self.assertEqual(graph[key]["inputs"]["image1"], ["4", 0])
            self.assertEqual(graph[key]["inputs"]["image2"], ["5", 0])
            self.assertEqual(graph[key]["inputs"]["vae"], ["3", 0])
        self.assertEqual(graph["14"]["inputs"]["steps"], 40)
        self.assertEqual(graph["14"]["inputs"]["latent_image"], ["13", 0])
        self.assertEqual(graph["7"]["inputs"]["images"], ["15", 0])
        self.assertIn("exact same fictional character", graph["9"]["inputs"]["prompt"])
        self.assertFalse(any("Lora" in n["class_type"] for n in graph.values()))

    def test_unsupported_model_and_same_image_rejected(self):
        plan = load_plan(PLAN)
        for a, b, model in (("same.png", "same.png", MODELS[0]),
                            ("a.png", "b.png", "unknown")):
            with self.assertRaises(ValueError):
                workflow(plan, plan["shots"][2], a, b, model, 7, "trial")
