"""Checkpoint reuse tests: exact completed narration, no new model calls."""
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import wave

from scripts.prepare_short_storyteller import pad_speech, LINES, RATE
from scripts.reuse_short_storyteller import verify_voice
from scripts.qualify_storyteller import REFERENCE_SHA
from scripts.episode_narration_contract import REVISION
from scripts.audition_neural_voice import PACKAGE
from scripts.trial_ltx_motion import PROMPTS
from test_motion_preview_sync import fixture, NAME


class VoiceReuseTests(TestCase):
    def test_exact_voice_reuse_and_tamper_refusal(self):
        with TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            motion = root/NAME
            fixture(root)
            trial = json.loads((motion/"trial.json").read_text())
            trial["command"] += ["--prompt",PROMPTS["plant-line"]]
            raw = json.dumps(trial).encode()
            (motion/"trial.json").write_bytes(raw)
            result = json.loads((motion/"result.json").read_text())
            result.update(trial_sha256=sha256(raw).hexdigest(),frames=97,fps=24)
            (motion/"result.json").write_text(json.dumps(result))
            voice = root/"voice"
            voice.mkdir()
            with wave.open(str(voice/"mastered.wav"),"wb") as wav:
                wav.setparams((2,2,RATE,0,"NONE","not compressed"))
                wav.writeframes(b"\xe8\x03\x18\xfc"*(RATE*3))
            pad_speech(voice/"mastered.wav",voice/"speech",97,24,LINES["plant-line"])
            row = {"schema":"penny.short-storyteller-trial/v1",
                   "source_video_sha256":result["video_sha256"],"reference_sha256":REFERENCE_SHA,
                   "model_revision":REVISION,"mlx_audio":PACKAGE,"text":LINES["plant-line"],
                   "owner_approved":False,"publication_authorized":False}
            raw = json.dumps(row).encode()
            (voice/"trial.json").write_bytes(raw)
            prepared = {"schema":"penny.short-storyteller-result/v1",
                        "source_video_sha256":result["video_sha256"],
                        "trial_sha256":sha256(raw).hexdigest(),"state":"prepared",
                        "speech_sha256":sha256((voice/"speech/narration.wav").read_bytes()).hexdigest(),
                        "captions_sha256":sha256((voice/"speech/captions.srt").read_bytes()).hexdigest(),
                        "owner_approved":False,"publication_authorized":False}
            (voice/"result.json").write_text(json.dumps(prepared))
            with patch("scripts.reuse_short_storyteller.verify_reference") as reference:
                self.assertEqual(verify_voice(voice,motion,"plant-line"),prepared)
                reference.assert_called_once()
                with self.assertRaises(ValueError):
                    verify_voice(voice,motion,"bloom-line")
                (voice/"speech/captions.srt").write_text("changed")
                with self.assertRaises(ValueError):
                    verify_voice(voice,motion,"plant-line")
