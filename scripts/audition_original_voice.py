"""Audition original narrator identities; no third-party voice reference."""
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
MODEL = "mlx-community/Qwen3-TTS-12Hz-1.7B-VoiceDesign-4bit"
PROFILES = {
    "storyteller": "Warm, resonant adult male voice, neutral American English. "
                   "An intimate professional storyteller with natural emphasis, "
                   "quiet suspense and purposeful pauses. Conversational, not theatrical.",
    "documentary": "Rich low-mid register adult male voice, neutral American English. "
                   "Confident cinematic documentary narration, precise diction, "
                   "measured pacing and subtle emotional variation, never monotone.",
    "curiosity": "Expressive adult male voice, neutral American English. "
                 "Friendly intelligent explainer, agile natural rhythm, genuine "
                 "curiosity and restrained excitement, never shouting or salesy.",
}


def command(model, text, profile, folder):
    try:
        if profile not in PROFILES or not isinstance(text, str) or not text.strip():
            raise ValueError("Unknown original narrator or empty narration")
        return [sys.executable, "-m", "mlx_audio.tts.generate",
                "--model", str(model), "--text", text,
                "--instruct", PROFILES[profile], "--lang_code", "English",
                "--output_path", str(folder)]
    except Exception:
        logger.exception("Voice design command refused")
        raise


def audition(storyboard, output):
    try:
        if sys.platform != "darwin" or os.uname().machine != "arm64":
            raise ValueError("Apple Silicon owner-side audition required")
        if version("mlx-audio") != PACKAGE:
            raise ValueError("Unexpected MLX-Audio version")
        text = story(storyboard)["scenes"][0]["narration"]
        root = Path(output).resolve()
        root.mkdir(mode=0o700, exist_ok=False)
        (root / "script.txt").write_text(text, encoding="utf-8")
        from huggingface_hub import snapshot_download
        model = Path(snapshot_download(repo_id=MODEL)).resolve(strict=True)
        env = {**os.environ, "HF_HUB_OFFLINE": "1"}
        report = {"schema": "penny.original-voice-audition/v1", "model": MODEL,
                  "model_revision": model.name, "mlx_audio": PACKAGE,
                  "samples": [], "perceptual_approved": False,
                  "native_accepted": False, "publication_authorized": False}
        for profile, description in PROFILES.items():
            logger.info("Designing original narrator: %s", profile)
            folder = root / profile
            folder.mkdir(mode=0o700)
            start = time.monotonic()
            subprocess.run(command(model, text, profile, folder),
                           env=env, check=True, timeout=600)
            wavs = sorted(folder.glob("*.wav"))
            if len(wavs) != 1:
                raise ValueError("Expected one complete audition WAV")
            target = root / (profile + ".wav")
            subprocess.run(["/opt/homebrew/bin/ffmpeg", "-nostdin", "-v", "error",
                            "-n", "-i", str(wavs[0]), "-ac", "1", "-ar", str(RATE),
                            "-c:a", "pcm_s16le", str(target)], check=True, timeout=30)
            report["samples"].append({"profile": profile, "description": description,
                                      "file": target.name,
                                      "elapsed_seconds": round(time.monotonic()-start, 2),
                                      **measure(target)})
        (root / "report.json").write_text(json.dumps(report, indent=2))
        return report
    except Exception:
        logger.exception("Original narrator audition stopped; preserve evidence")
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("storyboard")
    parser.add_argument("output")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    print(json.dumps(audition(args.storyboard, args.output), indent=2))
