"""Preview delivery is separate from production, approval and accepted products."""
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from scripts.export_reference_previews import export
from scripts.sync_reference_previews import publish

NAME = "anchor-only-20261215T141852Z"
IMAGE = b"\xff\xd8fixture\xff\xd9"


def fixture(root, name=NAME):
    path = root/name
    path.mkdir()
    trial = json.dumps({"schema": "penny.print-reference-trial/v1",
                        "asset": "water-line"}).encode()
    (path/"trial.json").write_bytes(trial)
    (path/"preview.jpg").write_bytes(IMAGE)
    (path/"result.json").write_text(json.dumps({
        "schema": "penny.print-reference-result/v1", "asset": "water-line",
        "trial_sha256": sha256(trial).hexdigest(), "preview_sha256": sha256(IMAGE).hexdigest(),
        "state": "awaiting_owner", "owner_approved": False, "publication_authorized": False}))
    return path


class PreviewSyncTests(TestCase):
    def test_complete_only_and_idempotent(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            source, dest = root/"source", root/"dest"
            source.mkdir()
            dest.mkdir()
            fixture(source)
            (source/"anchor-only-20261215T141853Z").mkdir()
            batch = export(source, [])
            self.assertEqual(len(batch["previews"]), 1)
            row = publish(dest, batch)
            path = dest/f"FLUX-{NAME}.jpg"
            self.assertEqual(row["delivered"], [path.name])
            self.assertEqual(path.read_bytes(), IMAGE)
            self.assertEqual(path.stat().st_mode & 0o777, 0o644)
            self.assertEqual(publish(dest, batch), row)
            self.assertEqual(export(source, [NAME])["previews"], [])

    def test_corrupt_source_refused(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            path = fixture(root)
            (path/"preview.jpg").write_bytes(b"changed")
            row = export(root, [])
            self.assertEqual(row["previews"], [])
            self.assertEqual(row["refused"], [NAME])

    def test_no_overwrite_and_tamper_refusal(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            source, dest = root/"source", root/"dest"
            source.mkdir()
            dest.mkdir()
            fixture(source)
            batch = export(source, [])
            path = dest/f"FLUX-{NAME}.jpg"
            path.write_bytes(b"earlier file")
            with self.assertRaises(ValueError):
                publish(dest, batch)
            self.assertEqual(path.read_bytes(), b"earlier file")
            batch["previews"][0]["sha256"] = "a"*64
            with self.assertRaises(ValueError):
                publish(dest, batch)
            self.assertEqual(list(dest.iterdir()), [path])


    def test_quality_candidates_require_complete_matching_evidence(self):
        with TemporaryDirectory() as temp:
            pilot = Path(temp).resolve()
            source, dest = pilot/"reference-trials", pilot/"dest"
            source.mkdir()
            dest.mkdir()
            baseline = pilot/"continuity-story-01"
            baseline.mkdir()
            def candidate(parent,name,steps):
                path = fixture(parent,name)
                trial_path = path/"trial.json"
                trial = json.loads(trial_path.read_text())
                trial.update(asset="plant-line",steps=steps,owner_approved=False)
                trial_raw = json.dumps(trial).encode()
                trial_path.write_bytes(trial_raw)
                raw = b"candidate fixture"
                (path/"candidate.png").write_bytes(raw)
                result_path = path/"result.json"
                result = json.loads(result_path.read_text())
                result.update(asset="plant-line",trial_sha256=sha256(trial_raw).hexdigest(),
                              candidate_sha256=sha256(raw).hexdigest())
                result_path.write_text(json.dumps(result))
                return path,result
            base,_ = candidate(baseline,"plant-line",28)
            v2,result = candidate(source,"plant-composition-v2",28)
            step,step_result = candidate(source,"step-plant-line-16",16)
            # A finished render without a comparison is not yet a review revision.
            batch = export(source,[])
            self.assertEqual([r["trial"] for r in batch["previews"]],["continuity-plant-line"])
            comparison = {"schema":"penny.garden-composition-result/v1",
                          "candidate_sha256":result["candidate_sha256"],
                          "preview_sha256":result["preview_sha256"],
                          "owner_approved":False,"publication_authorized":False,
                          "state":"awaiting_owner"}
            (v2/"comparison.json").write_text(json.dumps(comparison))
            (step/"comparison.json").write_text(json.dumps({
                "schema":"penny.print-reference-comparison/v1","candidate_sha256":step_result["candidate_sha256"],
                "owner_approved":False,"baseline_steps":28,"candidate_steps":16,"quality":"awaiting_owner"}))
            batch = export(source,[])
            self.assertEqual({r["trial"] for r in batch["previews"]},
                             {"continuity-plant-line","plant-composition-v2","step-plant-line-16"})
            report = publish(dest,batch)
            self.assertEqual(len(report["delivered"]),3)
            self.assertEqual(export(source,["continuity-plant-line","plant-composition-v2","step-plant-line-16"])["previews"],[])
            (v2/"candidate.png").write_bytes(b"changed")
            self.assertIn("plant-composition-v2",export(source,[])["refused"])
            # A directory named like a continuity preview cannot spoof the fixed path.
            fixture(source,"continuity-bloom-line")
            self.assertNotIn("continuity-bloom-line",[r["trial"] for r in export(source,[])["previews"]])
