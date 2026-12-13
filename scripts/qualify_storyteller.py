"""Qualify the owner-selected synthetic narrator on unseen narration."""
import argparse
from importlib.metadata import version
import json
import logging
import os
from pathlib import Path
import subprocess
import sys
import time

if __package__:
    from .audition_neural_voice import measure, PACKAGE, RATE
    from .animated_story_contract import story
else:
    from audition_neural_voice import measure, PACKAGE, RATE
    from animated_story_contract import story

logger = logging.getLogger(__name__)
MODEL = "mlx-community/Qwen3-TTS-12Hz-1.7B-Base-4bit"
REFERENCE_SHA = "d03cfbffff4af6bb2fbb4ccc6d612a2e39f0f1c2321fa9b95823f499e975239d"
DESIGN_REV = "5c390979e4b93af5f2932f90742ca99c7dd04687"
# Immutable transcript of the owner-selected reference recording, not a new story.
REFERENCE_TEXT = ("Maya wakes up to a message from her brother. He asks if she liked his birthday gift. "
                  "She types the usual polite reply, but her fingers stop. Instead, she writes that "
                  "the sweater is itchy and she has already put it in a drawer. Something is very wrong.")


def verify_reference(reference, transcript, expected):
    try:
        if measure(reference)["sha256"] != REFERENCE_SHA:
            raise ValueError("Not the owner-selected Storyteller recording")
        if transcript.read_text(encoding="utf-8") != expected:
            raise ValueError("Reference transcript differs from opening narration")
    except Exception:
        logger.exception("Storyteller identity verification failed")
        raise


def command(model, reference, transcript, text, folder):
    try:
        if not text.strip() or not transcript.strip():
            raise ValueError("Empty narration or reference transcript")
        return [sys.executable, "-m", "mlx_audio.tts.generate",
                "--model", str(model), "--text", text, "--ref_audio", str(reference),
                "--ref_text", transcript, "--lang_code", "English",
                "--output_path", str(folder)]
    except Exception:
        logger.exception("Narrator command rejected")
        raise


def qualify(storyboard, reference, transcript, output):
    try:
        if sys.platform != "darwin" or os.uname().machine != "arm64":
            raise ValueError("Apple Silicon owner-side qualification required")
        if version("mlx-audio") != PACKAGE:
            raise ValueError("Unexpected MLX-Audio version")
        scenes = story(storyboard)["scenes"]
        reference, transcript = Path(reference), Path(transcript)
        original = scenes[0]["narration"]
        verify_reference(reference, transcript, original)
        root = Path(output).resolve()
        root.mkdir(mode=0o700, exist_ok=False)
        # Retain the exact approved original, never replace it with a clone.
        ref = root / "reference.wav"
        ref.write_bytes(reference.read_bytes())
        ref_text = root / "reference.txt"
        ref_text.write_text(original, encoding="utf-8")
        verify_reference(ref, ref_text, original)
        from huggingface_hub import snapshot_download
        model = Path(snapshot_download(repo_id=MODEL)).resolve(strict=True)
        env = {**os.environ, "HF_HUB_OFFLINE": "1"}
        report = {"schema": "penny.narrator-consistency/v1",
                  "profile": "storyteller", "reference_sha256": REFERENCE_SHA,
                  "design_revision": DESIGN_REV, "model": MODEL,
                  "model_revision": model.name, "mlx_audio": PACKAGE,
                  "samples": [], "perceptual_approved": False,
                  "native_accepted": False, "publication_authorized": False}
        # Two new scenes and a repeat of scene two in a separate process.
        for name, index in (("scene-02", 1), ("scene-03", 2), ("scene-02-repeat", 1)):
            logger.info("Testing Storyteller on %s", name)
            text = scenes[index]["narration"]
            (root / (name + ".txt")).write_text(text, encoding="utf-8")
            folder = root / name
            folder.mkdir(mode=0o700)
            start = time.monotonic()
            subprocess.run(command(model, ref, original, text, folder),
                           env=env, check=True, timeout=600)
            wavs = sorted(folder.glob("*.wav"))
            if len(wavs) != 1:
                raise ValueError("Expected one complete generated WAV")
            target = root / (name + ".wav")
            subprocess.run(["/opt/homebrew/bin/ffmpeg", "-nostdin", "-v", "error",
                            "-n", "-i", str(wavs[0]), "-ac", "1", "-ar", str(RATE),
                            "-c:a", "pcm_s16le", str(target)], check=True, timeout=30)
            report["samples"].append({"scene": index + 1, "file": target.name,
                                      "elapsed_seconds": round(time.monotonic()-start, 2),
                                      **measure(target)})
        verify_reference(ref, ref_text, original)
        (root / "report.json").write_text(json.dumps(report, indent=2))
        return report
    except Exception:
        logger.exception("Narrator consistency trial stopped; preserve evidence")
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("storyboard", "reference", "transcript", "output"):
        parser.add_argument(name)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    print(json.dumps(qualify(args.storyboard, args.reference, args.transcript,
                             args.output), indent=2))
