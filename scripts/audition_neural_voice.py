"""Owner-only neural voice audition; preserve the first video and live services."""
import argparse
from array import array
from hashlib import sha256
from importlib.metadata import version
import json
import logging
import os
from pathlib import Path
import subprocess
import sys
import time
import wave

if __package__:
    from .animated_story_contract import story
else:
    from animated_story_contract import story

logger = logging.getLogger(__name__)
MODEL = "mlx-community/Qwen3-TTS-12Hz-1.7B-CustomVoice-4bit"
PACKAGE = "0.6.10"
VOICES = ("Ryan", "Aiden")
RATE = 24000


def measure(path, *, min_seconds=3, max_seconds=90):
    """Check normalized PCM for duration, audible signal and exact identity."""
    try:
        if not 1 <= min_seconds <= max_seconds <= 90:
            raise ValueError("Invalid voice measurement bounds")
        path = Path(path)
        if path.is_symlink() or not path.is_file():
            raise ValueError("Missing or unsafe voice recording")
        with wave.open(str(path), "rb") as src:
            count = src.getnframes()
            if ((src.getnchannels(), src.getsampwidth(), src.getframerate(),
                 src.getcomptype()) != (1, 2, RATE, "NONE")
                    or not min_seconds * RATE <= count <= max_seconds * RATE):
                raise ValueError(f"Invalid voice audition format or duration: {count / RATE:.3f}s; expected {min_seconds}–{max_seconds}s, mono PCM16 at {RATE} Hz")
            raw = src.readframes(count)
        if len(raw) != count * 2:
            raise ValueError("Truncated voice audition")
        pcm = array("h", raw)
        if sys.byteorder != "little":
            pcm.byteswap()
        peak = max(abs(x) for x in pcm)
        rms = (sum(x * x for x in pcm) / count) ** 0.5
        if rms < 100 or peak >= 32767:
            raise ValueError("Voice audition silent or clipped")
        return {"seconds": count / RATE, "peak": peak, "rms": round(rms, 2),
                "sha256": sha256(path.read_bytes()).hexdigest()}
    except Exception:
        logger.exception("Voice audition measurement failed")
        raise


def audition(storyboard, output):
    try:
        if sys.platform != "darwin" or os.uname().machine != "arm64":
            raise ValueError("Apple Silicon owner-side trial required")
        if version("mlx-audio") != PACKAGE:
            raise ValueError("Unexpected MLX-Audio version")
        text = story(storyboard)["scenes"][0]["narration"]
        root = Path(output).resolve()
        root.mkdir(mode=0o700, exist_ok=False)
        (root / "script.txt").write_text(text, encoding="utf-8")
        # Resolve the public model once, then use its exact local snapshot.
        from huggingface_hub import snapshot_download
        model = Path(snapshot_download(repo_id=MODEL)).resolve(strict=True)
        env = {**os.environ, "HF_HUB_OFFLINE": "1"}
        report = {"schema": "penny.voice-audition/v1", "model": MODEL,
                  "model_revision": model.name, "mlx_audio": PACKAGE,
                  "samples": [], "perceptual_approved": False,
                  "native_accepted": False, "publication_authorized": False}
        for voice in VOICES:
            logger.info("Auditioning %s", voice)
            folder = root / voice
            folder.mkdir(mode=0o700)
            start = time.monotonic()
            subprocess.run([sys.executable, "-m", "mlx_audio.tts.generate",
                            "--model", str(model), "--text", text,
                            "--voice", voice, "--lang_code", "English",
                            "--output_path", str(folder)],
                           env=env, check=True, timeout=600)
            wavs = sorted(folder.glob("*.wav"))
            if len(wavs) != 1:
                raise ValueError("Expected one complete audition WAV")
            target = root / (voice.lower() + ".wav")
            subprocess.run(["/opt/homebrew/bin/ffmpeg", "-nostdin", "-v", "error",
                            "-n", "-i", str(wavs[0]), "-ac", "1", "-ar", str(RATE),
                            "-c:a", "pcm_s16le", str(target)], check=True, timeout=30)
            report["samples"].append({"voice": voice, "file": target.name,
                                      "elapsed_seconds": round(time.monotonic()-start, 2),
                                      **measure(target)})
        (root / "report.json").write_text(json.dumps(report, indent=2))
        return report
    except Exception:
        logger.exception("Voice audition stopped; keep partial evidence")
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("storyboard")
    parser.add_argument("output")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    print(json.dumps(audition(args.storyboard, args.output), indent=2))
