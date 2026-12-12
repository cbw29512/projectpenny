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
                    "title":"Test story","fiction":True,"scenes":[scene]*8}))
            with self.assertRaises(ValueError):
                story(path)


    def test_preflight_rejects_malformed_story_before_rendering(self):
        scene = {"title": "Scene", "location": "office", "action": "talk",
                 "narration": "An original fictional scene with enough narration."}
        valid = {"schema": "penny.animated-story/v1", "fiction": True,
                 "title": "Test story", "scenes": [scene] * 8}
        invalid = [
            {k: v for k, v in valid.items() if k != "title"},
            {**valid, "title": "   "},
            {**valid, "title": ["Not text"]},
            {**valid, "scenes": {str(i): scene for i in range(8)}},
            {**valid, "scenes": [None] * 8},
            {**valid, "scenes": [{**scene, "title": ["Not text"]}] * 8},
            {**valid, "scenes": [{**scene, "title": " "}] * 8},
            {**valid, "scenes": [{**scene, "narration": ["word"] * 40}] * 8},
            {**valid, "scenes": [{**scene, "narration": " " * 50}] * 8},
            {**valid, "scenes": [{**scene, "location": ["office"]}] * 8},
            [],
        ]
        with TemporaryDirectory() as folder:
            path = Path(folder) / "story.json"
            path.write_text(json.dumps(valid), encoding="utf-8")
            self.assertEqual(story(path), valid)
            for index, payload in enumerate(invalid):
                with self.subTest(case=index):
                    path.write_text(json.dumps(payload), encoding="utf-8")
                    with self.assertRaises(ValueError):
                        story(path)

    def test_duplicate_storyboard_keys_refused(self):
        scene = {"title": "Scene", "location": "office", "action": "talk",
                 "narration": "An original fictional scene with enough narration."}
        valid = {"schema": "penny.animated-story/v1", "fiction": True,
                 "title": "Test story", "scenes": [scene] * 8}
        raw = json.dumps(valid)
        with TemporaryDirectory() as folder:
            path = Path(folder) / "story.json"
            for payload in (raw.replace('"title": "Test story"',
                                        '"title": "Other", "title": "Test story"'),
                            raw.replace('"action": "talk"',
                                        '"action": "walk", "action": "talk"', 1)):
                path.write_text(payload, encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "Duplicate storyboard key"):
                    story(path)
