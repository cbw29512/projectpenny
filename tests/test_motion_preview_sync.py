"""Motion preview delivery and exact render reuse, without video inference."""
import json
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from scripts.export_motion_previews import export
from scripts.sync_motion_previews import publish
from scripts.reuse_ltx_motion import reusable

NAME = "ltx-garden-motion-20261215T164210Z"
OTHER = "ltx-garden-motion-20261215T163552Z"
CLIP = b"\x00\x00\x00\x18ftypfixture"
SOURCE = b"source fixture"


def fixture(root, name=NAME, clip=CLIP):
    path = root/name
    path.mkdir()
    trial = {"schema": "penny.ltx-motion-trial/v1",
             "source_sha256": sha256(SOURCE).hexdigest(), "model": "fixture",
             "command": ["generate", "--image", str(path/"source.png"),
                         "--output", str(path/"candidate.mp4"), "--seed", "42"],
             "owner_approved": False, "publication_authorized": False}
    raw = json.dumps(trial).encode()
    (path/"trial.json").write_bytes(raw)
    (path/"source.png").write_bytes(SOURCE)
    (path/"candidate.mp4").write_bytes(clip)
    (path/"result.json").write_text(json.dumps({"schema": "penny.ltx-motion-result/v1",
        "trial_sha256": sha256(raw).hexdigest(), "video_sha256": sha256(clip).hexdigest(),
        "state": "awaiting_owner", "full_decode": True, "owner_approved": False,
        "publication_authorized": False}))
    return trial


class MotionDeliveryTests(TestCase):
    def test_duplicate_clips_delivered_once(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            source, dest = root/"source", root/"dest"
            source.mkdir()
            dest.mkdir()
            fixture(source)
            fixture(source, OTHER)
            batch = export(source, [])
            self.assertEqual(len(batch["previews"]), 1)
            result = publish(dest, batch)
            self.assertEqual(result["delivered"], ["LTX-"+sha256(CLIP).hexdigest()+".mp4"])
            self.assertEqual(publish(dest, batch), result)
            self.assertEqual(export(source, [sha256(CLIP).hexdigest()])["previews"], [])
            target = dest/result["delivered"][0]
            target.write_bytes(b"wrong")
            with self.assertRaises(ValueError):
                publish(dest, batch)
            self.assertEqual(target.read_bytes(), b"wrong")

    def test_source_change_refused(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            fixture(root)
            (root/NAME/"source.png").write_bytes(b"wrong")
            result = export(root, [])
            self.assertEqual(result["previews"], [])
            self.assertEqual(result["refused"], [NAME])

    def test_exact_reuse_and_conflict(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            expected = fixture(root)
            fixture(root, OTHER)
            found = reusable(root, expected)
            self.assertEqual(found[1]["video_sha256"], sha256(CLIP).hexdigest())
            self.assertIsNone(reusable(root, {**expected, "model": "other"}))
            fixture(root, "ltx-garden-motion-01", CLIP+b"different")
            with self.assertRaises(ValueError):
                reusable(root, expected)


    def test_narrated_delivery_and_changed_input(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            source, dest = root/"source", root/"dest"
            source.mkdir()
            dest.mkdir()
            folder = source/"garden-narrated-motion-01"/"final"
            folder.mkdir(parents=True)
            payloads = {"source.mp4": CLIP, "preview.mp4": CLIP+b"narrated",
                        "script.json": b'["Hello."]', "narration.wav": b"fixture audio",
                        "captions.srt": b"fixture caption"}
            for name, raw in payloads.items():
                (folder/name).write_bytes(raw)
            def digest(name):
                return sha256(payloads[name]).hexdigest()
            plan = {"schema":"penny.motion-narration-plan/v1",
                    "video_sha256":digest("source.mp4"),
                    "script":{"sha256":digest("script.json")},
                    "audio":{"sha256":digest("narration.wav")},
                    "captions":{"sha256":digest("captions.srt")},
                    "output_size":[1080,1920],"owner_approved":False,
                    "publication_authorized":False}
            (folder/"plan.json").write_text(json.dumps(plan))
            (folder/"result.json").write_text(json.dumps({
                "schema":"penny.motion-narration-result/v1",
                "plan_sha256":sha256(json.dumps(plan,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest(),
                "source_video_sha256":digest("source.mp4"),"video":"preview.mp4",
                "state":"awaiting_owner","owner_approved":False,"publication_authorized":False,
                "technical_inspection":{"schema":"penny.owner-media-inspection/v1",
                    "status":"passed","full_decode":True,"production_authorized":False,
                    "width":1080,"height":1920,"captions_sha256":digest("captions.srt"),
                    "video_sha256":digest("preview.mp4")}}))
            fixture(source)
            batch = export(source,[digest("source.mp4")])
            self.assertEqual(len(batch["previews"]),1)
            self.assertEqual(publish(dest,batch)["delivered"],["LTX-"+digest("preview.mp4")+".mp4"])
            self.assertEqual(export(source,[digest("source.mp4"),digest("preview.mp4")])["previews"],[])
            (folder/"narration.wav").write_bytes(b"changed audio")
            batch = export(source,[digest("source.mp4")])
            self.assertEqual(batch["previews"],[])
            self.assertEqual(batch["refused"],["garden-narrated-motion-01"])
