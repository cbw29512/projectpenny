"""A different project exercises the same graph paths without pilot names."""
from pathlib import Path
from unittest import TestCase
from scripts.cinematic_shot_graph import load_plan, workflow as image
from scripts.character_reference_graph import workflow as refine, MODELS
from scripts.cinematic_motion_graph import workflow as motion
from scripts.video_project_direction import targets

PLAN = Path(__file__).resolve().parents[1] / "examples/faceless/lighthouse_shots.json"


class ProjectDirectionTests(TestCase):
    def test_non_pilot_character_and_scene_are_data_driven(self):
        plan = load_plan(PLAN)
        self.assertEqual(plan["anchor_shot"], "07-keeper")
        self.assertEqual(targets(plan), ("08-beacon",))
        shot = plan["shots"][1]
        text = image(plan, shot, "sdxl", 1, "out")["2"]["inputs"]["text"]
        self.assertIn("brass robot", text)
        text = refine(plan, shot, "target.png", "anchor.png", MODELS[0],
                      1, "out")["9"]["inputs"]["prompt"]
        self.assertIn("red scarf", text)
        self.assertIn("remove extra arms", text)
        self.assertNotIn("Maya", text)
        text = motion(shot, "input.png", "out", 1)["5"]["inputs"]["text"]
        self.assertIn("raises its arm", text)
        self.assertNotIn("phone", text)
        text = image(plan, plan["shots"][2], "sdxl", 1, "out")["2"]["inputs"]["text"]
        self.assertNotIn("brass robot", text)
        with self.assertRaises(ValueError):
            refine(plan, plan["shots"][2], "target.png", "anchor.png", MODELS[0], 1, "out")
