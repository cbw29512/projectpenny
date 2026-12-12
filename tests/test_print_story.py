"""Offline print graph, geometry and caption regressions."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from scripts.visual_story_compile import compile_project
from scripts.print_story_contract import load_job, image_box, placement
from scripts.print_story_graph import print_graph
from scripts.export_story_interior import caption_lines

PROJECT = Path(__file__).resolve().parents[1] / "examples/visual_story/lighthouse.json"


class PrintTests(TestCase):
    def test_shared_graph_produces_distinct_print_directions(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "jobs"
            compile_project(PROJECT, root)
            for kind in ("coloring_book", "comic_book"):
                job, digest = load_job(root, kind)
                panel = job["layout"]["pages"][0]["panels"][0]
                graph, size = print_graph(job, job["assets"][0], panel, "sdxl", 7, "test")
                self.assertIn("brass robot", graph["2"]["inputs"]["text"].lower())
                self.assertEqual(graph["4"]["inputs"]["width"], size[0])
                self.assertEqual(graph["4"]["inputs"]["height"], size[1])
                if kind == "coloring_book":
                    self.assertIn("pure white", graph["2"]["inputs"]["text"])
                    self.assertGreater(size[1], size[0])
                box, dpi = placement(image_box(job["layout"], panel), *size)
                self.assertLess(dpi, 300)
            jobpath = root / "comic_book.json"
            jobpath.write_text(jobpath.read_text() + " ")
            with self.assertRaises(ValueError):
                load_job(root, "comic_book")

    def test_caption_overflow_and_unsupported_glyphs_refused(self):
        self.assertEqual(caption_lines("A small test.", 120, lambda s: len(s)*6),
                         ["A small test."])
        with self.assertRaises(ValueError):
            caption_lines("x"*50, 100, lambda s: len(s)*6)
        with self.assertRaises(ValueError):
            caption_lines("a b c d e f g h i j k l m n o p", 30, lambda s: len(s)*6)
        with self.assertRaises(ValueError):
            caption_lines("é", 100, len)
