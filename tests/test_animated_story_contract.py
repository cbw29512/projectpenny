"""Long-form story and cumulative animation timing regression tests."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts.animated_story_contract import frame_count, story, RATE, FPS


class AnimatedStoryContractTests(unittest.TestCase):
    def test_original_story_has_substantive_narration(self):
        root = Path(__file__).resolve().parents[1]
        data = story(root / "examples/faceless/truth_day.json")
        self.assertEqual(len(data["scenes"]), 30)
        self.assertGreaterEqual(sum(len(s["narration"].split()) for s in data["scenes"]), 1400)
        self.assertEqual(len({s["location"] for s in data["scenes"]}), 7)
        self.assertTrue(data["fiction"])

    def test_exact_cumulative_frame_budget(self):
        samples = [RATE * 17 + 13, RATE * 21 + 499, RATE * 9 + 1587] * 10
        pos = frames = 0
        for count in samples:
            frames += frame_count(pos, count)
            pos += count
        self.assertEqual(frames, (pos * FPS + RATE - 1) // RATE)
        for start, count in ((-1, RATE), (0, 0), (0, RATE*91), (True, RATE)):
            with self.assertRaises(ValueError):
                frame_count(start, count)

    def test_unrecognized_action_refused(self):
        scene = {"title":"Scene", "location":"office", "action":"invalid",
                 "narration":"A fictional scene with more than forty characters."}
        with TemporaryDirectory() as folder:
            path = Path(folder) / "story.json"
            path.write_text(json.dumps({"schema":"penny.animated-story/v1",
                    "fiction":True,"scenes":[scene]*8}))
            with self.assertRaises(ValueError):
                story(path)
