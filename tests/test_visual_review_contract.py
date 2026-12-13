"""Visual decisions preserve good work and reject stale or incomplete evidence."""
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from scripts.cinematic_shot_graph import load_plan
from scripts.visual_review_contract import decide, CRITERIA

PLAN = Path(__file__).resolve().parents[1] / "examples/faceless/lighthouse_shots.json"


class VisualReviewTests(TestCase):
    def test_retain_repair_block_and_retry_limit(self):
        plan = load_plan(PLAN)
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            report = root / "report.json"
            review = root / "review.json"
            candidates = [{"shot": "08-beacon", "sha256": s * 64} for s in "ab"]
            data = {"schema": "penny.visual-review/v1", "shot": "08-beacon",
                    "attempt": 0, "reviewer": "fixture",
                    "plan_sha256": sha256(PLAN.read_bytes()).hexdigest(),
                    "direction_sha256": plan["direction_sha256"],
                    "candidates": [{"sha256": c["sha256"], "correction": "",
                                    "criteria": {key: {"status": "pass",
                                                       "observation": "fixture evidence"}
                                                 for key in CRITERIA}}
                                   for c in candidates]}
            def write():
                report.write_text(json.dumps({"candidates": candidates,
                                             "repair_attempt": data["attempt"]}))
                data["artwork_report_sha256"] = sha256(report.read_bytes()).hexdigest()
                review.write_text(json.dumps(data))
            with patch("scripts.visual_review_contract.selected", return_value=b"image"):
                write()
                self.assertEqual(decide(PLAN, root, review)["action"], "retain_candidate")
                for row in data["candidates"]:
                    row["criteria"]["anatomy"]["status"] = "fail"
                    row["correction"] = "Remove extra arm."
                write()
                result = decide(PLAN, root, review)
                self.assertEqual(result["action"], "refine_character")
                self.assertEqual(result["next_attempt"], 1)
                self.assertFalse(result["review_authenticated"])
                data["attempt"] = 4
                write()
                self.assertEqual(decide(PLAN, root, review)["action"], "hold")
                data["attempt"] = 0
                data["candidates"][1]["criteria"]["identity"]["status"] = "blocked"
                write()
                self.assertEqual(decide(PLAN, root, review)["action"], "hold")
                data["candidates"][0]["criteria"].pop("style")
                write()
                with self.assertRaises(ValueError):
                    decide(PLAN, root, review)
