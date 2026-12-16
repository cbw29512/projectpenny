"""Test actual PCM timeline preparation without running a speech model."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
import wave

from scripts.prepare_short_storyteller import pad_speech, TEXT, RATE
from scripts.inspect_private_video import cues


class ShortStorytellerTests(TestCase):
    def recording(self, path, samples):
        pcm = b"\xe8\x03\x18\xfc"*samples
        with wave.open(str(path),"wb") as wav:
            wav.setparams((2,2,RATE,0,"NONE","not compressed"))
            wav.writeframes(pcm)
        return pcm

    def test_preserve_pcm_and_pad_exact_frame_timeline(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            pcm = self.recording(root/"mastered.wav", 3*RATE)
            result = pad_speech(root/"mastered.wav",root/"speech",97,24,TEXT)
            self.assertEqual(result["timeline_samples"],194000)
            self.assertEqual(result["silence_samples"],50000)
            with wave.open(str(root/"speech/narration.wav"),"rb") as wav:
                self.assertEqual(wav.getnframes(),194000)
                self.assertEqual(wav.readframes(194000),pcm+b"\0"*200000)
            self.assertEqual(cues((root/"speech/captions.srt").read_bytes()),[(0,3000,TEXT)])
            with self.assertRaises(FileExistsError):
                pad_speech(root/"mastered.wav",root/"speech",97,24,TEXT)

    def test_excess_narration_never_truncated(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            for samples in (5*RATE, RATE*3//2):
                self.recording(root/"mastered.wav",samples)
                with self.assertRaises(ValueError):
                    pad_speech(root/"mastered.wav",root/"speech",97,24,TEXT)
                self.assertFalse((root/"speech").exists())

    def test_two_second_scene_and_long_audition_default(self):
        from scripts.audition_neural_voice import measure
        with TemporaryDirectory() as temp:
            root = Path(temp)
            self.recording(root/"mastered.wav",2*RATE)
            result = pad_speech(root/"mastered.wav",root/"speech",97,24,TEXT)
            self.assertEqual(result["timeline_samples"],194000)
            self.assertEqual(result["spoken_samples"],96000)
            self.assertEqual(result["silence_samples"],98000)
            raw = root/"raw.wav"
            with wave.open(str(raw),"wb") as wav:
                wav.setparams((1,2,24000,0,"NONE","not compressed"))
                wav.writeframes(b"\xe8\x03"*48000)
            with self.assertRaises(ValueError):
                measure(raw)
            self.assertEqual(measure(raw,min_seconds=2,max_seconds=97/24)["seconds"],2)
