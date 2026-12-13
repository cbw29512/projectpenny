"""One story feeds all three output contracts; invalid layouts fail closed."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from scripts.visual_story_project import load, validate
from scripts.visual_story_compile import compile_project
from scripts.cinematic_shot_graph import load_plan, workflow

PROJECT = Path(__file__).resolve().parents[1] / "examples/visual_story/lighthouse.json"


class VisualStoryTests(TestCase):
    def test_all_formats_compile_and_video_uses_existing_engine(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "jobs"
            manifest = compile_project(PROJECT, root)
            self.assertEqual(len(manifest["jobs"]), 4)
            for name, digest in manifest["jobs"].items():
                self.assertEqual(sha256((root / name).read_bytes()).hexdigest(), digest)
            plan = load_plan(root / "video-shots.json")
            graph = workflow(plan, plan["shots"][1], "sdxl", 42, "trial")
            self.assertIn("brass robot", graph["2"]["inputs"]["text"].lower())
            comic = json.loads((root / "comic_book.json").read_text())
            color = json.loads((root / "coloring_book.json").read_text())
            self.assertEqual(comic["assets"][0]["beat"], color["assets"][0]["beat"])
            self.assertNotEqual(comic["assets"][0]["style"], color["assets"][0]["style"])
            self.assertFalse(manifest["native_accepted"])

    def test_overlap_and_wrong_asset_style_rejected(self):
        project, _ = load(PROJECT)
        bad = deepcopy(project)
        bad["outputs"]["comic_book"]["pages"][0]["panels"][1]["rect"] = [0, 0, 500, 500]
        with self.assertRaises(ValueError):
            validate(bad)
        bad = deepcopy(project)
        bad["outputs"]["coloring_book"]["pages"][0]["panels"][0]["asset"] = "storm-color"
        with self.assertRaises(ValueError):
            validate(bad)

    def test_multicast_video_is_not_silently_dropped(self):
        project, _ = load(PROJECT)
        project["characters"].append({"id": "friend", "description": "Silver robot",
                                      "continuity": "Silver shell."})
        project["assets"][1]["characters"].append("friend")
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "project.json"
            path.write_text(json.dumps(project))
            output = Path(tmp) / "jobs"
            with self.assertRaises(ValueError):
                compile_project(path, output)
            self.assertFalse(output.exists())
