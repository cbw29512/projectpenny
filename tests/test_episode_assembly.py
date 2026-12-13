"""Verify frame-derived PCM padding, exact caption offsets and preflight."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import wave

from scripts.episode_audio_join import combine
from scripts.assemble_private_episode import assemble
from scripts.inspect_private_video import cues


class EpisodeAssemblyTests(TestCase):
    def test_pcm_and_caption_boundaries(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            audio=root/"voice.wav"
            with wave.open(str(audio),"wb") as out:
                out.setparams((2,2,48000,0,"NONE","not compressed"))
                out.writeframes(b"\1\0\1\0"*47000)
            cap=root/"scene.srt"
            cap.write_text("1\n00:00:00,100 --> 00:00:00,900\nA line\n")
            row={"audio":str(audio),"audio_sha256":sha256(audio.read_bytes()).hexdigest(),
                 "captions":str(cap),"captions_sha256":sha256(cap.read_bytes()).hexdigest(),
                 "frames":30,"samples":47000}
            self.assertEqual(combine([row,row],root),96000)
            with wave.open(str(root/"narration.wav"),"rb") as src:
                self.assertEqual(src.getnframes(),96000)
                self.assertEqual(src.readframes(48000)[-4000:],b"\0"*4000)
            self.assertEqual(cues((root/"captions.srt").read_bytes()),
                             [(100,900,"A line"),(1100,1900,"A line")])

    def test_preview_does_not_encode(self):
        with patch("scripts.assemble_private_episode.reconcile",
                   return_value=("p",[{"frames":14400}])), \
             patch("scripts.assemble_private_episode.worker_slot") as slot, \
             patch("scripts.assemble_private_episode.run_ff") as ff:
            report=assemble("s","n","c","m","map","out")
            self.assertFalse(report["complete"])
            self.assertFalse(report["publication_authorized"])
            slot.assert_not_called()
            ff.assert_not_called()
