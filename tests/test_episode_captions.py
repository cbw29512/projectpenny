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
            (out/"scene-02"/"report.json").write_text("{}")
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


    def test_partial_recovery_preserves_original_and_is_bounded(self):
        from scripts.caption_recovery import archive_incomplete
        with TemporaryDirectory() as tmp:
            target=Path(tmp)/"scene-01"
            target.mkdir()
            (target/"transcribed.srt").write_text("unverified raw evidence")
            archived=archive_incomplete(target)
            self.assertFalse(target.exists())
            self.assertEqual((archived/"transcribed.srt").read_text(),"unverified raw evidence")
            target.mkdir()
            with self.assertRaises(ValueError):
                archive_incomplete(target)
            self.assertTrue(target.is_dir())

    def test_completed_or_unsafe_report_never_archived(self):
        from scripts.caption_recovery import archive_incomplete
        with TemporaryDirectory() as tmp:
            target=Path(tmp)/"scene-01"
            target.mkdir()
            (target/"report.json").write_text("invalid report")
            with self.assertRaises(ValueError):
                archive_incomplete(target)
            self.assertTrue((target/"report.json").is_file())

    def test_partial_scene_recovers_and_verifies_exact_caption_result(self):
        from contextlib import nullcontext
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            script=root/"story.json"
            script.write_text("{}")
            voice={"scene":1}
            (root/"report.json").write_text(json.dumps({
                "schema":"penny.private-episode-narration/v1",
                "story_sha256":sha256(script.read_bytes()).hexdigest(),
                "scene_count":1,"scenes":[voice],"complete":True,"deferred":False,
                "native_accepted":False,"publication_authorized":False}))
            out=root/"out"
            target=out/"scene-01"
            target.mkdir(parents=True)
            (target/"transcribed.srt").write_text("old")
            row={"scene":1,"directory":str(target),"transcript_verified":True}
            def infer(*args,**kwargs):
                self.assertFalse(target.exists())
                self.assertEqual((out/"scene-01.incomplete-1"/"transcribed.srt").read_text(),"old")
                target.mkdir()
                (target/"report.json").write_text("{}")
            with patch("scripts.run_episode_captions.story",return_value={
                       "scenes":[{"narration":"a"}]}), \
                 patch("scripts.run_episode_captions.verify_scene",return_value=voice), \
                 patch("scripts.run_episode_captions.model_identity",return_value=root), \
                 patch("scripts.run_episode_captions.worker_slot",return_value=nullcontext()), \
                 patch("scripts.run_episode_captions.verify_captions",return_value=row), \
                 patch("scripts.run_episode_captions.subprocess.run",side_effect=infer) as generate:
                result=run(script,root,root,root,out,apply=True)
                self.assertTrue(result["complete"])
                generate.assert_called_once()
