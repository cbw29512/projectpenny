"""Offline contract and compiler regression tests; no inference required."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from scripts.creative_exam_contract import check_project
from scripts.visual_story_compile import compile_project


def fixture():
    # Reuse the real schema example; expand counts for this specific exam.
    project = json.loads((Path(__file__).resolve().parents[1] /
                          "examples/visual_story/lighthouse.json").read_text())
    assets = project["assets"]
    for source, key in (("storm-line", "third-line"), ("storm-color", "third-color"),
                        ("beacon-color", "fourth-color")):
        asset = deepcopy(next(a for a in assets if a["id"] == source))
        asset["id"] = key
        assets.append(asset)
    out = project["outputs"]
    page = deepcopy(out["coloring_book"]["pages"][0])
    page["panels"][0]["asset"] = "third-line"
    out["coloring_book"]["pages"].append(page)
    page = deepcopy(out["comic_book"]["pages"][0])
    for panel, key in zip(page["panels"], ("third-color", "fourth-color")):
        panel["asset"] = key
    out["comic_book"]["pages"].append(page)
    shot = deepcopy(out["comic_video"]["shots"][0])
    shot["asset"] = "third-color"
    out["comic_video"]["shots"].append(shot)
    return project


class CreativeExamTests(unittest.TestCase):
    def test_compiles_all_formats(self):
        project = check_project(fixture())
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "project.json"
            source.write_text(json.dumps(project))
            result = compile_project(source, root / "jobs")
            self.assertEqual(set(result["jobs"]), {"coloring_book.json",
                "comic_book.json", "video-shots.json", "video-assets.json"})
            self.assertFalse(result["publication_authorized"])

    def test_wrong_page_count(self):
        project = fixture()
        project["outputs"]["coloring_book"]["pages"].pop()
        with self.assertRaises(ValueError):
            check_project(project)

    def test_wrong_trim(self):
        project = fixture()
        project["outputs"]["comic_book"]["trim_width_mils"] = 8000
        with self.assertRaises(ValueError):
            check_project(project)

    def test_missing_character(self):
        project = fixture()
        project["assets"][0]["characters"] = []
        with self.assertRaises(ValueError):
            check_project(project)

    def test_missing_caption(self):
        project = fixture()
        project["outputs"]["comic_book"]["pages"][0]["panels"][0]["caption"] = ""
        with self.assertRaises(ValueError):
            check_project(project)

    def test_overlap(self):
        project = fixture()
        project["outputs"]["comic_book"]["pages"][0]["panels"][1]["rect"] = [0, 0, 1000, 480]
        with self.assertRaises(ValueError):
            check_project(project)
