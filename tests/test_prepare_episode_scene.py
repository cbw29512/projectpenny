"""Real scene preparation fixtures: no model, host service or renderer required."""
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
import wave
import textwrap
import struct
import zlib

from scripts.cinematic_shot_graph import load_plan
from scripts.prepare_episode_scene import prepare
from scripts.reuse_mpt_subtitles import REV
from scripts.episode_direction import project,direction
from scripts.animated_story_contract import story

ROOT=Path(__file__).resolve().parents[1]/"examples/faceless"


def digest(raw):
    return sha256(raw).hexdigest()


def fixture_png(index):
    """Valid RGB PNG using only the standard library in offline CI."""
    def chunk(kind, data):
        return (struct.pack(">I",len(data))+kind+data+
                struct.pack(">I",zlib.crc32(kind+data)))
    width,height=1344,768
    pixels=(b"\0"+bytes((20+index,40,60))*width)*height
    return (b"\x89PNG\r\n\x1a\n"+
            chunk(b"IHDR",struct.pack(">IIBBBBB",width,height,8,2,0,0,0))+
            chunk(b"IDAT",zlib.compress(pixels))+chunk(b"IEND",b""))


def fixture(root):
    """Exact storyboard words with synthetic timing, audio and artwork."""
    old=load_plan(ROOT/"truth_day_opening_shots.json")
    data=story(ROOT/"truth_day.json")
    spec=direction(data,ROOT/"truth_day_episode_direction.json")[0]
    text=spec["narration"]
    words=text.split()
    half=len(words)//2
    timed=root/"timed"
    timed.mkdir()
    raw=(f"1\n00:00:00,000 --> 00:00:09,000\n{' '.join(words[:half])}\n\n"
         f"2\n00:00:10,000 --> 00:00:19,000\n{' '.join(words[half:])}\n").encode()
    for name in ("transcribed.srt","captions.srt"):
        (timed/name).write_bytes(raw)
    voice=root/"voice"
    (voice/"speech").mkdir(parents=True)
    (voice/"script.json").write_text(json.dumps(textwrap.wrap(text,width=78,break_long_words=False,break_on_hyphens=False)))
    with wave.open(str(voice/"speech/narration.wav"),"wb") as wav:
        wav.setparams((2,2,48000,0,"NONE","not compressed"))
        wav.writeframes(b"\0"*20*48000*4)
    audio=digest((voice/"speech/narration.wav").read_bytes())
    (timed/"report.json").write_text(json.dumps({"schema":"penny.private-timed-subtitles/v1",
          "backend_revision":REV,"faster_whisper":"1.1.0","audio_sha256":audio,
          "raw_sha256":digest(raw),"caption_sha256":digest(raw),"duration_ms":20000,"cues":2}))
    plan=root/"plan.json"
    plan.write_text(json.dumps(project(old,2,spec,timed,text,20000)))
    plan_hash=digest(plan.read_bytes())
    rows=[]
    for i,shot in enumerate(load_plan(plan)["shots"][1:]):
        png=fixture_png(i)
        rows.append((shot["id"],png,{"action":"retain_candidate","shot":shot["id"],
                     "sha256":digest(png),"plan_sha256":plan_hash,"direction_sha256":plan_hash,
                     "native_accepted":False,"review_authenticated":False,
                     "publication_authorized":False}))
    return plan,2,voice,{"mastered_sha256":audio,"mastered":{"samples":960000}},timed,rows


class ScenePreparationTests(TestCase):
    def test_real_scene_prepares_and_reuses_exact_timeline(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            args=fixture(root)
            out=root/"prepared"
            edit=prepare(*args,out)
            self.assertEqual(edit["scene"],2)
            self.assertEqual([r["frames"] for r in edit["shots"]],[300,300])
            self.assertEqual(prepare(*args,out),edit)
            self.assertTrue((out/"report.json").is_file())

    def test_failed_alignment_leaves_no_committed_scene(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            args=fixture(root)
            (args[2]/"script.json").write_text('["Incorrect narration"]')
            out=root/"prepared"
            with self.assertRaises(ValueError):
                prepare(*args,out)
            self.assertFalse(out.exists())
            self.assertEqual(len(list(root.glob("prepared.staging-*"))),1)

    def test_wrong_plan_decision_refused_before_staging(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            args=fixture(root)
            args[-1][0][2]["plan_sha256"]="0"*64
            with self.assertRaises(ValueError):
                prepare(*args,root/"prepared")
            self.assertFalse(list(root.glob("prepared*")))
