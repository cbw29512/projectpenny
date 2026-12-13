"""Ensure exact narrator identity and restart behavior without MLX in CI."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from scripts.episode_narration_contract import identity,pinned_model,MODEL,REVISION
from scripts.run_episode_narration import produce,run


class EpisodeNarrationTests(TestCase):
    def test_pinned_snapshot_and_text_identity(self):
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/("models--"+MODEL.replace("/","--"))/"snapshots"/REVISION
            path.mkdir(parents=True)
            self.assertEqual(pinned_model(path),path.resolve())
            with self.assertRaises(ValueError):
                pinned_model(path.parent)
            self.assertNotEqual(identity("p",1,"a"),identity("p",1,"b"))

    def test_resume_never_runs_existing_scene_inference(self):
        with TemporaryDirectory() as tmp, \
             patch("scripts.run_episode_narration.verify_scene",return_value={"fixture":1}) as verify, \
             patch("scripts.run_episode_narration.worker_slot") as slot, \
             patch("scripts.run_episode_narration.supervised") as generate:
            self.assertEqual(produce(Path(tmp),{},"text",None,None,None,None),{"fixture":1})
            verify.assert_called_once()
            slot.assert_not_called()
            generate.assert_not_called()

    def test_preflight_does_not_generate(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            script=root/"story.json"
            script.write_text("{}")
            scenes=[{"narration":"Opening"},{"narration":"Next"}]
            with patch("scripts.run_episode_narration.story",return_value={"scenes":scenes}), \
                 patch("scripts.run_episode_narration.verify_reference"), \
                 patch("scripts.run_episode_narration.pinned_model",return_value=root), \
                 patch("scripts.run_episode_narration.produce") as produce:
                result=run(script,root/"ref",root/"text",root,root/"out","a"*64)
                self.assertFalse(result["complete"])
                self.assertEqual(len(result["scenes"]),2)
                self.assertTrue(all(r["state"]=="pending" for r in result["scenes"]))
                produce.assert_not_called()


    def test_new_opening_uses_reference_transcript_not_new_script(self):
        from scripts.qualify_storyteller import REFERENCE_TEXT
        from contextlib import nullcontext
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            script=root/"story.json"
            script.write_text("{}")
            scenes=[{"narration":"A completely new opening."}]
            with patch("scripts.run_episode_narration.story",return_value={"scenes":scenes}), \
                 patch("scripts.run_episode_narration.verify_reference") as verify, \
                 patch("scripts.run_episode_narration.pinned_model",return_value=root):
                result=run(script,root/"ref",root/"text",root,root/"out","a"*64)
                self.assertFalse(result["complete"])
                self.assertTrue(all(call.args[2]==REFERENCE_TEXT for call in verify.call_args_list))
                with self.assertRaises(ValueError):
                    run(script,root/"ref",root/"text",root,root/"out","a"*64,qualification=root)
            # A different first scene must enter actual synthesis rather than
            # copying the pilot's original recorded words.
            with patch("scripts.run_episode_narration.worker_slot",return_value=nullcontext()), \
                 patch("scripts.run_episode_narration.command",return_value=["fixture"]) as cmd, \
                 patch("scripts.run_episode_narration.reclaim",return_value={}), \
                 patch("scripts.run_episode_narration.supervised",side_effect=RuntimeError("fixture stop")):
                with self.assertRaisesRegex(RuntimeError,"fixture stop"):
                    produce(root/"new-scene",{"scene":1},"A completely new opening.",
                            root/"ref",REFERENCE_TEXT,root,"a"*64)
                self.assertEqual(cmd.call_args.args[2:4],(REFERENCE_TEXT,"A completely new opening."))
