"""Owner-side local narration and SRT preparation; no native release authority."""
import argparse
import json
import logging
from pathlib import Path
import subprocess
import sys
import wave

logger = logging.getLogger(__name__)
RATE = 24000
CHANNELS = 1
WIDTH = 2
MAX_SEGMENTS = 60
MAX_SECONDS = 180
MAX_INPUT = 16384


def read_segments(path):
    """Bound the input; each line is a single caption and spoken segment."""
    try:
        with Path(path).open("rb") as source:
            raw = source.read(MAX_INPUT + 1)
        if len(raw) > MAX_INPUT:
            raise ValueError("Narration script exceeds byte budget")
        rows = json.loads(raw)
        if type(rows) is not list or not 1 <= len(rows) <= MAX_SEGMENTS:
            raise ValueError("Expected bounded JSON list of caption lines")
        for row in rows:
            if (type(row) is not str or not 1 <= len(row) <= 84
                    or row != row.strip() or any(ord(c) < 32 or ord(c) == 127 for c in row)):
                raise ValueError("Invalid single-line caption")
        return rows
    except Exception:
        logger.exception("Narration script refused")
        raise


def stamp(frames):
    """Round cumulative sample boundaries down once; avoid per-clip drift."""
    ms = frames * 1000 // RATE
    sec, milli = divmod(ms, 1000)
    minutes, sec = divmod(sec, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02d}:{minutes:02d}:{sec:02d},{milli:03d}"


def assemble(rows, clips, root):
    """Join fixed-format PCM clips and derive timing from actual sample counts."""
    try:
        if not rows or len(rows) != len(clips):
            raise ValueError("Missing narration clips")
        root = Path(root)
        # Validate every input before creating final artifacts.
        chunks, counts, total = [], [], 0
        for clip in clips:
            with wave.open(str(clip), "rb") as src:
                if (src.getnchannels(), src.getsampwidth(), src.getframerate(),
                        src.getcomptype()) != (CHANNELS, WIDTH, RATE, "NONE"):
                    raise ValueError("Unexpected narration PCM format")
                count = src.getnframes()
                if count < RATE // 10 or total + count > RATE * MAX_SECONDS:
                    raise ValueError("Narration duration outside pilot budget")
                data = src.readframes(count)
                if len(data) != count * WIDTH * CHANNELS:
                    raise ValueError("Truncated narration")
                chunks.append(data)
                counts.append(count)
                total += count
        pos, captions = 0, []
        for idx, (line, count) in enumerate(zip(rows, counts), 1):
            captions.append(f"{idx}\n{stamp(pos)} --> {stamp(pos + count)}\n{line}\n")
            pos += count
        # The caller supplies a fresh private directory. Never overwrite.
        with (root / "narration.wav").open("xb") as raw:
            with wave.open(raw, "wb") as out:
                out.setparams((CHANNELS, WIDTH, RATE, total, "NONE", "not compressed"))
                for data in chunks:
                    out.writeframesraw(data)
        with (root / "captions.srt").open("x", encoding="utf-8") as out:
            out.write("\n".join(captions))
        return {"segments": len(rows), "samples": total, "duration_ms": total * 1000 // RATE}
    except Exception:
        logger.exception("Narration assembly stopped")
        raise


def synthesize(script, output):
    """Use the verified MacBook tools; do not accept arbitrary shell commands."""
    try:
        if sys.platform != "darwin":
            raise ValueError("MacBook local speech required")
        rows = read_segments(script)
        root = Path(output)
        root.mkdir(mode=0o700, exist_ok=False)
        clips = []
        for idx, line in enumerate(rows, 1):
            textfile = root / f"line-{idx:03d}.txt"
            aiff = root / f"line-{idx:03d}.aiff"
            pcm = root / f"line-{idx:03d}.wav"
            textfile.write_text(line, encoding="utf-8")
            subprocess.run(["/usr/bin/say", "-o", str(aiff), "-f", str(textfile)],
                           check=True, timeout=30)
            subprocess.run(["/opt/homebrew/bin/ffmpeg", "-nostdin", "-v", "error",
                            "-n", "-i", str(aiff), "-ac", str(CHANNELS),
                            "-ar", str(RATE), "-c:a", "pcm_s16le", str(pcm)],
                           check=True, timeout=30)
            clips.append(pcm)
        return assemble(rows, clips, root)
    except Exception:
        logger.exception("Local speech generation stopped; preserve diagnostic files")
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("script", help="JSON array of original caption lines")
    parser.add_argument("output", help="Fresh output directory")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    try:
        print(json.dumps(synthesize(args.script, args.output), sort_keys=True))
        return 0
    except Exception:
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
