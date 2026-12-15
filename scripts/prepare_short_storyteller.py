"""Prepare one Storyteller utterance for a retained, short motion clip.

One synthesis attempt, no time stretching. A measured tail of silence fills
the existing frame timeline. Whole-utterance captions are not word timing.
"""
import argparse
from fractions import Fraction
from hashlib import sha256
from importlib.metadata import version
import json
import logging
import os
from pathlib import Path
import platform
import subprocess
import wave

from penny.qc.macbook_admission import worker_slot
from scripts.audition_neural_voice import measure, PACKAGE
from scripts.episode_narration_contract import pinned_model, REVISION
from scripts.qualify_storyteller import command, verify_reference, REFERENCE_TEXT, REFERENCE_SHA
from scripts.master_opening_voice import master_recording
from scripts.episode_audio_join import stamp
from scripts.export_motion_previews import verified
from scripts.mlx_resident_monitor import supervised
from scripts.run_print_draft import require_idle
from scripts.trial_print_reference import observe_idle, write
from scripts.prepared_video_contract import speech_preflight
from scripts.remux_timed_subtitles import checked_bytes

logger = logging.getLogger(__name__)
TEXT = "Little by little, the garden comes alive."
RATE = 48000
LINES = {"water-line": TEXT,
         "plant-line": "Our little robot plants a seed with care.",
         "bloom-line": "Soon, bright flowers fill the little garden."}


def pad_speech(mastered, output, frames, fps, text):
    try:
        if type(frames) is not int or type(fps) is not int or not 1 <= frames <= 2400 or not 1 <= fps <= 60:
            raise ValueError("Invalid motion timeline")
        target = Fraction(frames*RATE, fps)
        if target.denominator != 1:
            raise ValueError("Motion timeline not aligned to PCM samples")
        with wave.open(str(mastered), "rb") as src:
            if (src.getnchannels(), src.getsampwidth(), src.getframerate(), src.getcomptype()) != (2,2,RATE,"NONE"):
                raise ValueError("Require mastered stereo PCM")
            samples = src.getnframes()
            if not 3*RATE <= samples <= target or target-samples > RATE*3//2:
                raise ValueError("Narration does not fit motion; retain raw take")
            pcm = src.readframes(samples)
        if len(pcm) != samples*4:
            raise ValueError("Truncated mastered speech")
        output = Path(output)
        output.mkdir(mode=0o700, exist_ok=False)
        with (output/"narration.wav").open("xb") as stream:
            with wave.open(stream, "wb") as wav:
                wav.setparams((2,2,RATE,0,"NONE","not compressed"))
                wav.writeframes(pcm+b"\0"*(4*(int(target)-samples)))
        write(output/"script.json", [text])
        (output/"captions.srt").write_text(
            f"1\n00:00:00,000 --> {stamp(samples*1000//RATE)}\n{text}\n", encoding="utf-8")
        speech_preflight(output/"script.json", output)
        return {"spoken_samples": samples, "timeline_samples": int(target),
                "silence_samples": int(target)-samples, "caption_basis": "whole_utterance"}
    except Exception:
        logger.exception("Short narration preparation refused")
        raise


def run(source, model, reference, transcript, output, *, asset="water-line"):
    try:
        if (platform.system(), platform.machine(), version("mlx-audio")) != ("Darwin","arm64",PACKAGE):
            raise ValueError("Require existing qualified Apple Silicon voice environment")
        model = pinned_model(model)
        reference, transcript = map(Path, (reference, transcript))
        verify_reference(reference, transcript, REFERENCE_TEXT)
        trial, motion, _ = verified(Path(source))
        from scripts.trial_ltx_motion import PROMPTS
        if trial["command"][trial["command"].index("--prompt")+1] != PROMPTS[asset]:
            raise ValueError("Narration asset differs from motion prompt")
        text = LINES[asset]
        if (motion["frames"], motion["fps"]) != (97,24):
            raise ValueError("This pilot is scoped to the existing four-second clip")
        root = Path(output).absolute()
        env = {**os.environ, "HF_HUB_OFFLINE":"1", "TRANSFORMERS_OFFLINE":"1",
               "HF_HUB_DISABLE_TELEMETRY":"1"}
        def prepare():
            root.mkdir(mode=0o700, exist_ok=False)
            (root/"generated").mkdir(mode=0o700)
            (root/"reference.wav").write_bytes(checked_bytes(reference,8*1024**2))
            (root/"reference.txt").write_bytes(checked_bytes(transcript,16384))
            verify_reference(root/"reference.wav",root/"reference.txt",REFERENCE_TEXT)
            write(root/"trial.json", {"schema":"penny.short-storyteller-trial/v1",
                  "source_video_sha256":motion["video_sha256"],"reference_sha256":REFERENCE_SHA,
                  "model_revision":REVISION,"mlx_audio":PACKAGE,"text":text,
                  "owner_approved":False,"publication_authorized":False})
        def record(row):
            with (root/"memory.jsonl").open("a",encoding="utf-8") as stream:
                stream.write(json.dumps(row)+"\n")
        with worker_slot("penny"):
            require_idle()
            supervised(command(model,root/"reference.wav",REFERENCE_TEXT,text,root/"generated"),
                       env=env,log=root/"renderer.log",record=record,observe=observe_idle,
                       prepare=prepare,settle_after_exit=True)
            wavs = sorted((root/"generated").glob("*.wav"))
            if len(wavs)!=1 or wavs[0].is_symlink():
                raise ValueError("Expected one generated voice take")
            raw = root/"raw.wav"
            subprocess.run(["/opt/homebrew/bin/ffmpeg","-nostdin","-v","error","-n",
                "-i",str(wavs[0]),"-ac","1","-ar","24000","-c:a","pcm_s16le",str(raw)],
                check=True,timeout=30)
            stats = measure(raw)
            mastered = master_recording(raw,root/"mastered.wav")
            details = pad_speech(root/"mastered.wav",root/"speech",97,24,text)
            result = {"schema":"penny.short-storyteller-result/v1","source_video_sha256":motion["video_sha256"],
                      "trial_sha256":sha256((root/"trial.json").read_bytes()).hexdigest(),
                      "raw":stats,"mastered":mastered,"timing":details,
                      "speech_sha256":sha256((root/"speech/narration.wav").read_bytes()).hexdigest(),
                      "captions_sha256":sha256((root/"speech/captions.srt").read_bytes()).hexdigest(),
                      "transcript_verified":False,"state":"prepared","owner_approved":False,
                      "publication_authorized":False}
            write(root/"result.json",result)
            return result
    except Exception:
        logger.exception("Storyteller trial stopped; preserve any generated take")
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source","model","reference","transcript","output"):
        parser.add_argument(name)
    parser.add_argument("--asset", choices=tuple(LINES), default="water-line")
    os.umask(0o077)
    logging.basicConfig(level=logging.INFO)
    print(json.dumps(run(**vars(parser.parse_args())),indent=2))
