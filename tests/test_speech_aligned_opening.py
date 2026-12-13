"""Speech alignment must use actual cue boundaries, not equal image durations."""
import unittest
from scripts.speech_aligned_opening import align

class SpeechAlignmentTests(unittest.TestCase):
    def test_actual_opening_timing(self):
        beats=["Maya wakes up to a message from her brother.",
               "He asks if she liked his birthday gift.",
               "She types the usual polite reply, but her fingers stop.",
               "Instead, she writes that the sweater is itchy and she has already put it in a drawer.",
               "Something is very wrong."]
        shots=[{"id":str(i),"beat":b} for i,b in enumerate(beats)]
        cues=[(0,2320,beats[0]),(2960,5100,beats[1]),
              (5740,7700,"She types the usual polite reply"),
              (8160,9360,"but her fingers stop"),(10220,10700,"Instead"),
              (10920,13100,"she writes that the sweater is itchy"),
              (13100,15340,"and she has already put it in a drawer"),
              (16080,18320,beats[4])]
        rows=align(shots,cues,18720)
        self.assertEqual([r["start_frame"] for r in rows],[0,89,172,307,482])
        self.assertEqual(sum(r["frames"] for r in rows),562)
        self.assertEqual(rows[3]["zoom_seconds"],6)
        with self.assertRaises(ValueError):
            align(shots,[(0,5100,beats[0]+" "+beats[1])]+cues[2:],18720)


class SceneRendererCLITests(unittest.TestCase):
    def test_exact_episode_cli_dispatch_and_legacy_default(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from unittest.mock import patch
        from scripts.render_speech_aligned_opening import main
        args=["mpt","plan","prepared","timed","rendered"]
        with patch("scripts.render_speech_aligned_opening.render",
                   return_value={"complete":True}) as render, redirect_stdout(StringIO()):
            main(args+["--scene","30"])
            render.assert_called_once_with(*args,scene=30)
            render.reset_mock()
            main(args)
            render.assert_called_once_with(*args,scene=1)

    def test_invalid_scene_refused_before_renderer(self):
        from contextlib import redirect_stderr
        from io import StringIO
        from unittest.mock import patch
        from scripts.render_speech_aligned_opening import main
        with patch("scripts.render_speech_aligned_opening.render") as render, redirect_stderr(StringIO()):
            with self.assertRaises(SystemExit):
                main(["mpt","plan","prepared","timed","rendered","--scene","0"])
            render.assert_not_called()

    def test_executable_module_advertises_scene_option(self):
        import subprocess
        import sys
        result=subprocess.run([sys.executable,"-m","scripts.render_speech_aligned_opening","--help"],
                              check=True,capture_output=True,text=True,timeout=20)
        self.assertIn("--scene",result.stdout)
