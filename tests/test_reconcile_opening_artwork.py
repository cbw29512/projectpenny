"""Exercise the mixed artwork handoff and reject identity mismatches."""
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from scripts.reconcile_opening_artwork import reconcile
from scripts.cinematic_shot_graph import load_plan, WIDTH, HEIGHT
from scripts.video_project_direction import targets



PLAN = Path(__file__).resolve().parents[1] / "examples/faceless/truth_day_opening_shots.json"


class ReconciliationTests(TestCase):
    def test_reconciles_only_exact_selected_anchor(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            originals = root / "originals"
            originals.mkdir()
            plan_hash = sha256(PLAN.read_bytes()).hexdigest()
            plan = load_plan(PLAN)
            required = targets(plan)
            shots = [s["id"] for s in plan["shots"]]
            raw = {shot: shot.encode() for shot in shots}
            hashes = {shot: sha256(data).hexdigest() for shot, data in raw.items()}
            common = {"schema": "penny.opening-artwork/v1", "plan_sha256": plan_hash,
                      "width": WIDTH, "height": HEIGHT, "checkpoint": "test"}
            candidates = [{"shot": shot, "sha256": hashes[shot], "file": shot+"-2.png"}
                          for shot in shots]
            (originals / "report.json").write_text(json.dumps(
                {**common, "candidates": candidates}))
            rows = []
            for candidate in candidates:
                shot = candidate["shot"]
                source = originals
                if shot in required:
                    source = root / shot
                    source.mkdir()
                    (source / "report.json").write_text(json.dumps({
                        **common, "candidates": [candidate],
                        "anchor_sha256": hashes[shots[0]],
                        "direction_sha256": plan["direction_sha256"],
                        "composition_sha256": hashes[shot]}))
                rows.append({"shot": shot, "sha256": hashes[shot], "directory": str(source)})
            choices = root / "choices.json"
            choices.write_text(json.dumps({"schema": "penny.artwork-selection/v1",
                                            "plan_sha256": plan_hash, "shots": rows}))
            with patch("scripts.reconcile_opening_artwork.selected",
                       side_effect=lambda p, s, shot, h: raw[shot]):
                report = reconcile(PLAN, originals, choices, root / "out")
                self.assertEqual(len(report["candidates"]), len(shots))
                self.assertFalse(report["creative_approved"])
                self.assertEqual((root / "out" / (shots[0]+"-1.png")).read_bytes(),
                                 raw[shots[0]])
                target = root / required[0] / "report.json"
                bad = json.loads(target.read_text())
                bad["anchor_sha256"] = "wrong"
                target.write_text(json.dumps(bad))
                with self.assertRaises(ValueError):
                    reconcile(PLAN, originals, choices, root / "refused")
                self.assertFalse((root / "refused").exists())
