"""Prepared local image-sequence assembly contract; reuse existing caption parser."""
import argparse
import json
import logging
import math
from pathlib import Path
import wave

if __package__:
    from .local_narration_captions import read_segments
    from .inspect_private_video import cues
else:
    from local_narration_captions import read_segments
    from inspect_private_video import cues

logger = logging.getLogger(__name__)


def speech_preflight(script, speech):
    try:
        speech = Path(speech)
        rows = read_segments(script)
        for name in ("narration.wav", "captions.srt"):
            path = speech / name
            if path.is_symlink() or not path.is_file() or not 0 < path.stat().st_size <= 64*1024*1024:
                raise ValueError("Missing or unsafe prepared speech")
        with wave.open(str(speech/"narration.wav"), "rb") as src:
            rate, frames = src.getframerate(), src.getnframes()
            if (src.getcomptype() != "NONE" or src.getsampwidth() != 2
                    or src.getnchannels() not in (1,2) or not 8000 <= rate <= 48000
                    or not 1 <= frames/rate <= 180):
                raise ValueError("Unsupported prepared PCM narration")
            if len(src.readframes(frames)) != frames*2*src.getnchannels():
                raise ValueError("Truncated narration")
        seconds = frames/rate
        with (speech/"captions.srt").open("rb") as src:
            captions = cues(src.read(65537))
        normalized = lambda value: " ".join(value.split())
        if (normalized(" ".join(rows)) != normalized(" ".join(row[2] for row in captions))
                or captions[-1][1] > math.ceil(seconds*1000)):
            raise ValueError("Prepared captions differ from script or exceed narration")
        return {"audio_seconds": seconds, "caption_count": len(captions)}
    except Exception:
        logger.exception("Prepared speech preflight refused")
        raise


def preflight(script, speech, materials):
    try:
        prepared = speech_preflight(script, speech)
        seconds = prepared["audio_seconds"]
        # This trial route is deliberately image-only. Video footage requires
        # a separate exact duration contract rather than guessed coverage.
        paths = [Path(p) for p in materials]
        if not 1 <= len(paths) <= 24 or len(set(paths)) != len(paths):
            raise ValueError("Invalid or repeated image sequence")
        if any(not p.is_absolute() or p.suffix.lower() != ".png" or
               p.is_symlink() or not p.is_file() for p in paths):
            raise ValueError("Prepared assembly requires distinct local PNG files")
        clip_seconds = math.ceil(seconds/len(paths))
        if (len(paths)-1)*clip_seconds >= seconds-0.2:
            raise ValueError("Equal integer clip duration would omit an intended image")
        return {**prepared, "clip_seconds":clip_seconds, "image_count":len(paths)}
    except Exception:
        logger.exception("Prepared video preflight refused")
        raise


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("script")
    parser.add_argument("speech")
    parser.add_argument("materials", nargs="+")
    args=parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    print(json.dumps(preflight(args.script,args.speech,args.materials)))
