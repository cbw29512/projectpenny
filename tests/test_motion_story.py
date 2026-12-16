"""Synthetic fixture tests plus a real FFmpeg multi-scene smoke test."""
from contextlib import nullcontext
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from unittest.mock import patch
import wave

from scripts.motion_story_contract import build
from scripts.export_motion_previews import export
from scripts.sync_motion_previews import publish
from scripts.assemble_motion_story import execute
from scripts.episode_audio_join import combine
from scripts.inspect_private_video import cues
from scripts.run_owner_short_video import fingerprint

BIN = next((p for p in ("/usr/bin","/opt/homebrew/bin")
            if all((Path(p)/n).is_file() for n in ("ffmpeg","ffprobe"))),None)


def fixture(parent, name, text, *, real=False):
    directory = parent/name
    root = directory/"final"
    root.mkdir(parents=True)
    source = root/"source.mp4"
    if real:
        subprocess.run([str(Path(BIN)/"ffmpeg"),"-nostdin","-v","error",
            "-f","lavfi","-i",f"color=c={name}:s=64x64:r=24","-frames:v","24",
            "-c:v","libx264","-pix_fmt","yuv420p",str(source)],check=True,timeout=30)
    else:
        source.write_bytes(b"\0\0\0\x18ftyp"+name.encode())
    (root/"preview.mp4").write_bytes(source.read_bytes()+b"fixture")
    (root/"script.json").write_text(json.dumps([text]))
    with wave.open(str(root/"narration.wav"),"wb") as wav:
        wav.setparams((2,2,48000,0,"NONE","not compressed"))
        wav.writeframes(b"\0"*48000*4)
    (root/"captions.srt").write_text(f"1\n00:00:00,000 --> 00:00:00,800\n{text}\n")
    def digest(name):
        return sha256((root/name).read_bytes()).hexdigest()
    plan = {"schema":"penny.motion-narration-plan/v1","video_sha256":digest("source.mp4"),
            "script":{"sha256":digest("script.json")},"audio":{"sha256":digest("narration.wav")},
            "captions":{"sha256":digest("captions.srt")},"native_size":[64,64],
            "timing":{"frames":24,"fps":24},"output_size":[1080,1920],
            "motion":"generated_video","owner_approved":False,"publication_authorized":False}
    (root/"plan.json").write_text(json.dumps(plan))
    (root/"result.json").write_text(json.dumps({
        "schema":"penny.motion-narration-result/v1","plan_sha256":fingerprint(plan),
        "source_video_sha256":digest("source.mp4"),"video":"preview.mp4",
        "state":"awaiting_owner","owner_approved":False,"publication_authorized":False,
        "technical_inspection":{"schema":"penny.owner-media-inspection/v1",
            "status":"passed","full_decode":True,"production_authorized":False,
            "width":1080,"height":1920,"captions_sha256":digest("captions.srt"),
            "video_sha256":digest("preview.mp4")}}))
    return directory


class MotionStoryTests(TestCase):
    def test_timeline_and_reuse_guards(self):
        with TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            a = fixture(root,"red","First.")
            b = fixture(root,"blue","Second.")
            plan = build([a,b])
            self.assertEqual(plan["frames"],48)
            self.assertNotEqual(fingerprint(plan),fingerprint(build([b,a])))
            with self.assertRaises(ValueError):
                build([a,a])
            output = root/"joined"
            output.mkdir()
            self.assertEqual(combine(plan["scenes"],output,fps=24),96000)
            self.assertEqual(cues((output/"captions.srt").read_bytes()),
                             [(0,800,"First."),(1000,1800,"Second.")])
            with patch("scripts.assemble_motion_story.worker_slot") as slot:
                with self.assertRaises(ValueError):
                    execute(plan,"0"*64,root/"never")
                slot.assert_not_called()
            (b/"final/narration.wav").write_bytes(b"changed")
            with self.assertRaises(ValueError):
                build([a,b])

    @skipUnless(BIN,"Existing FFmpeg required for synthetic encoding smoke test")
    def test_real_encoding_and_scene_order(self):
        # Only the synthetic media are rendered; no MLX, Hermes or owner assets.
        with TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            a = fixture(root,"red","First.",real=True)
            b = fixture(root,"blue","Second.",real=True)
            plan = build([a,b])
            out = root/"garden-motion-story-01"
            with patch("scripts.assemble_motion_story.worker_slot",return_value=nullcontext()):
                result = execute(plan,fingerprint(plan),out,binary_dir=BIN)
            self.assertEqual(result["frames"],48)
            self.assertTrue(result["technical_inspection"]["full_decode"])
            self.assertFalse(result["owner_approved"])
            def pixel(second):
                return subprocess.check_output([str(Path(BIN)/"ffmpeg"),"-nostdin","-v","error",
                    "-ss",str(second),"-i",str(out/"preview.mp4"),"-map","0:v:0","-frames:v","1",
                    "-vf","crop=2:2:540:960,scale=1:1","-pix_fmt","rgb24","-f","rawvideo","-"],
                    timeout=30)
            first,second = pixel(0.25),pixel(1.25)
            self.assertGreater(first[0],first[2]+100)
            self.assertGreater(second[2],second[0]+100)

            dest = root/"nas"
            dest.mkdir()
            batch = export(root,[])
            self.assertEqual(len(batch["previews"]),1)
            digest = result["technical_inspection"]["video_sha256"]
            self.assertEqual(publish(dest,batch)["delivered"],["LTX-"+digest+".mp4"])
            self.assertEqual(export(root,[digest])["previews"],[])
            # Change a sample in joined PCM while preserving the WAV structure.
            audio = out/"narration.wav"
            raw = bytearray(audio.read_bytes())
            raw[-1] ^= 1
            audio.write_bytes(raw)
            self.assertEqual(export(root,[])["refused"],[out.name])
