"""Recover completed TTS audio without inference; preserve all original evidence."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import wave

from scripts.finish_short_storyteller import finish
from scripts.prepare_short_storyteller import TEXT


class ShortVoiceRecoveryTests(TestCase):
    def test_recover_raw_and_refuse_overwrite(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            (root/"generated").mkdir()
            (root/"generated/take.wav").write_bytes(b"original fixture")
            (root/"trial.json").write_text("{}")
            with wave.open(str(root/"raw.wav"),"wb") as wav:
                wav.setparams((1,2,24000,0,"NONE","not compressed"))
                wav.writeframes(b"\xe8\x03"*60000)
            original = (root/"raw.wav").read_bytes()
            def normalized(source,target):
                target.write_bytes(original)
            def mastered(source,target):
                with wave.open(str(target),"wb") as wav:
                    wav.setparams((2,2,48000,0,"NONE","not compressed"))
                    wav.writeframes(b"\xe8\x03\xe8\x03"*120000)
                return {"seconds":2.5}
            motion = {"frames":97,"fps":24,"video_sha256":"a"*64}
            with patch("scripts.finish_short_storyteller.normalize",side_effect=normalized), \
                    patch("scripts.finish_short_storyteller.master_recording",side_effect=mastered) as master:
                result = finish(root,motion,TEXT)
                self.assertEqual(result["raw"]["seconds"],2.5)
                self.assertEqual(result["timing"]["timeline_samples"],194000)
                self.assertFalse(result["transcript_verified"])
                self.assertEqual((root/"raw.wav").read_bytes(),original)
                with self.assertRaises(ValueError):
                    finish(root,motion,TEXT)
                master.assert_called_once()
