"""Matching requirements and image-bound reviewer context."""
import json
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from scripts.video_review_brief import producer, reviewer
from scripts.visual_review_contract import CRITERIA

PLAN = Path(__file__).resolve().parents[1] / "examples/faceless/lighthouse_shots.json"


class RoleBriefTests(TestCase):
    def test_roles_share_project_criteria_and_require_reference(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            candidates = [{"shot": "07-keeper", "sha256": sha256(b"a").hexdigest(),
                           "file": "07-keeper-1.png"},
                          {"shot": "08-beacon", "sha256": sha256(b"b").hexdigest(),
                           "file": "08-beacon-1.png"}]
            (root / "report.json").write_text(json.dumps({"candidates": candidates}))
            with patch("scripts.video_review_brief.selected",
                       side_effect=lambda p, r, shot, h: b"a" if shot == "07-keeper" else b"b"):
                with self.assertRaises(ValueError):
                    reviewer(PLAN, "08-beacon", root, root)
                qc = reviewer(PLAN, "08-beacon", root, root, candidates[0]["sha256"])
                penny = producer(PLAN, "08-beacon")
                expected = dict(penny["context"])
                expected["shot"] = {k:v for k,v in expected["shot"].items() if k!="correction"}
                self.assertEqual(qc["context"], expected)
                self.assertNotIn("correction", qc["context"]["shot"])
                self.assertEqual(tuple(qc["context"]["criteria"]), CRITERIA)
                self.assertIn("red scarf", qc["context"]["continuity"])
                self.assertEqual([i["role"] for i in qc["requests"][0]["images"]],
                                 ["candidate", "reference"])
                self.assertFalse(qc["review_authenticated"])
                self.assertIn("actual candidate pixels", qc["instructions"])
                self.assertIn("Never self-approve", penny["instructions"])
