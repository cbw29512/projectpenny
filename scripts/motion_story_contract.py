"""Ordered, exact-hash timeline for completed narrated LTX scenes."""
from fractions import Fraction
from hashlib import sha256
import json
import logging
from pathlib import Path
import wave

from scripts.export_motion_previews import verified_narrated, read, MAX_CLIP
from scripts.prepared_video_contract import speech_preflight

logger = logging.getLogger(__name__)
FPS = 24
RATE = 48000
SIZE = [1080, 1920]


def scene(directory, index):
    try:
        directory = Path(directory)
        if not directory.is_absolute() or directory.resolve(strict=True) != directory:
            raise ValueError("Require canonical narrated scene directory")
        final = directory/"final"
        video_hash, _ = verified_narrated(directory)
        plan_raw = read(final/"plan.json", 65536)
        plan = json.loads(plan_raw)
        report = read(final/"result.json", 65536)
        frames = plan["timing"]["frames"]
        if (type(frames) is not int or not 1 <= frames <= 1440
                or plan["timing"]["fps"] != FPS or plan["output_size"] != SIZE
                or plan["motion"] != "generated_video"):
            raise ValueError("Require qualified portrait LTX scene at 24 fps")
        audio = final/"narration.wav"
        speech_preflight(final/"script.json", final)
        with wave.open(str(audio),"rb") as wav:
            samples = wav.getnframes()
            if ((wav.getnchannels(),wav.getsampwidth(),wav.getframerate(),wav.getcomptype())
                    != (2,2,RATE,"NONE") or not 0 <= frames*2000-samples <= 2000):
                raise ValueError("Scene PCM must fit exact 24 fps timeline")
        return {"scene":index,"directory":str(directory),"frames":frames,"samples":samples,
                "plan_file_sha256":sha256(plan_raw).hexdigest(),"result_sha256":sha256(report).hexdigest(),
                "preview_sha256":video_hash,"video":str(final/"source.mp4"),
                "video_sha256":plan["video_sha256"],"audio":str(audio),
                "audio_sha256":plan["audio"]["sha256"],"captions":str(final/"captions.srt"),
                "captions_sha256":plan["captions"]["sha256"],"native_size":plan["native_size"]}
    except Exception:
        logger.exception("Narrated scene refused")
        raise


def build(directories):
    try:
        if not 2 <= len(directories) <= 15:
            raise ValueError("Require 2–15 distinct completed scenes")
        rows = [scene(path,i) for i,path in enumerate(directories,1)]
        if len({r["video_sha256"] for r in rows}) != len(rows):
            raise ValueError("Duplicate motion footage is not a distinct scene")
        frames = sum(r["frames"] for r in rows)
        if frames > FPS*60:
            raise ValueError("Short-story timeline exceeds 60 seconds")
        return {"schema":"penny.motion-story-plan/v1","scenes":rows,"frames":frames,
                "fps":FPS,"duration_seconds":float(Fraction(frames,FPS)),
                "output_size":SIZE,"owner_approved":False,"publication_authorized":False}
    except Exception:
        logger.exception("Motion story plan refused")
        raise
