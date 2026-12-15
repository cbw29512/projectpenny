"""Offline LTX command, local cache and video-format checks."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from scripts.trial_ltx_motion import (cached_model, command_for, validate_probe,
                                     MODEL, WIDTH, HEIGHT, FRAMES, FPS)


class MotionTrialTests(TestCase):
    def test_exact_image_conditioned_command(self):
        root = Path("/private/trial")
        cmd = command_for("/local/ltx-2-mlx", root)
        self.assertEqual(cmd[cmd.index("--model")+1], MODEL)
        self.assertEqual(cmd[cmd.index("--image")+1], str(root/"source.png"))
        self.assertEqual(cmd[cmd.index("--frames")+1], str(FRAMES))
        self.assertIn("--no-audio", cmd)
        self.assertIn("--low-ram", cmd)

    def test_cache_requires_existing_local_snapshot(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            cache = root/"models--dgrauet--ltx-2.3-mlx-q8"
            (cache/"refs").mkdir(parents=True)
            revision = "a"*40
            (cache/"refs/main").write_text(revision)
            with self.assertRaises(ValueError):
                cached_model(root)
            snapshot = cache/"snapshots"/revision
            snapshot.mkdir(parents=True)
            (snapshot/"weights.safetensors").write_bytes(b"fixture")
            self.assertEqual(cached_model(root), revision)

    def test_clip_contract(self):
        stream = {"codec_type":"video", "width":WIDTH, "height":HEIGHT,
                  "nb_read_frames":str(FRAMES), "avg_frame_rate":f"{FPS}/1"}
        validate_probe({"streams":[stream]})
        with self.assertRaises(ValueError):
            validate_probe({"streams":[stream, {"codec_type":"audio"}]})
        with self.assertRaises(ValueError):
            validate_probe({"streams":[{**stream,"nb_read_frames":"1"}]})

    def test_distinct_garden_beats_keep_qualified_render_settings(self):
        root = Path("/private/trial")
        from scripts.prepare_short_storyteller import LINES, TEXT
        from scripts.trial_ltx_motion import PROMPTS, PROMPT
        self.assertEqual(set(LINES), set(PROMPTS))
        self.assertEqual(LINES["water-line"], TEXT)
        self.assertEqual(PROMPTS["water-line"], PROMPT)
        commands = [command_for("/local/ltx-2-mlx", root, asset=asset)
                    for asset in ("plant-line","water-line","bloom-line")]
        self.assertEqual(len({cmd[cmd.index("--prompt")+1] for cmd in commands}),3)
        for cmd in commands:
            self.assertEqual(cmd[cmd.index("--frames")+1],str(FRAMES))
            self.assertEqual(cmd[cmd.index("--seed")+1],"42001")
