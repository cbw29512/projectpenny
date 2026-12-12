"""Exercise caption batch gates and exact reuse without running Whisper in CI."""
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from scripts.run_episode_captions import run


class EpisodeCaptionTests(TestCase):
    def test_incomplete_voice_refused_before_transcription(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"story.json").write_text("{}")
            (root/"report.json").write_text('{"schema":"wrong"}')
            with patch("scripts.run_episode_captions.story",return_value={"scenes":[]}), \
                 patch("scripts.run_episode_captions.subprocess.run") as infer:
                with self.assertRaises(ValueError):
                    run(root/"story.json",root,root,root,root/"out",apply=True)
                infer.assert_not_called()

    def test_cached_caption_reuse_without_inference(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            script=root/"story.json"
            script.write_text("{}")
            voices=[{"scene":1},{"scene":2}]
            (root/"report.json").write_text(json.dumps({
                "schema":"penny.private-episode-narration/v1",
                "story_sha256":sha256(script.read_bytes()).hexdigest(),
                "scene_count":2,"scenes":voices,"complete":True,"deferred":False,
                "native_accepted":False,"publication_authorized":False}))
            out=root/"out"
            (out/"scene-02").mkdir(parents=True)
            rows=[{"scene":1,"directory":str(root/"old"),"transcript_verified":True},
                  {"scene":2,"directory":str(out/"scene-02"),"transcript_verified":True}]
            with patch("scripts.run_episode_captions.story",return_value={
                       "scenes":[{"narration":"a"},{"narration":"b"}]}), \
                 patch("scripts.run_episode_captions.verify_scene",side_effect=voices), \
                 patch("scripts.run_episode_captions.model_identity",return_value=root), \
                 patch("scripts.run_episode_captions.verify_captions",side_effect=rows+rows), \
                 patch("scripts.run_episode_captions.subprocess.run") as infer:
                result=run(script,root,root,root,out,opening_timed=root/"old",apply=True)
                self.assertTrue(result["complete"])
                self.assertFalse(result["native_accepted"])
                self.assertFalse(result["publication_authorized"])
                infer.assert_not_called()
