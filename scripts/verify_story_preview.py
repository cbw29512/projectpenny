"""Standalone evidence check for finished multi-scene motion previews.

The NAS exporter supplies its bounded reader; no inference or external imports.
"""
from hashlib import sha256
from io import BytesIO
import json
import logging
import wave

logger = logging.getLogger(__name__)


def story_video(directory, read, limit):
    try:
        if directory.is_symlink() or not directory.is_dir():
            raise ValueError("Unsafe story directory")
        plan = json.loads(read(directory/"plan.json", 65536))
        result = json.loads(read(directory/"result.json", 65536))
        digest = sha256(json.dumps(plan, sort_keys=True, separators=(",", ":"),
                                   allow_nan=False).encode()).hexdigest()
        checked = result["technical_inspection"]
        rows = plan["scenes"]
        if (plan["schema"] != "penny.motion-story-plan/v1"
                or result["schema"] != "penny.motion-story-result/v1"
                or result["plan_sha256"] != digest or result["state"] != "awaiting_owner"
                or result["video"] != "preview.mp4"
                or result["fps"] != plan["fps"] or plan["fps"] != 24
                or result["frames"] != plan["frames"]
                or not 2 <= len(rows) <= 15 or result["scene_count"] != len(rows)
                or not 1 <= plan["frames"] <= 1440
                or sum(r["frames"] for r in rows) != plan["frames"]
                or len({r["video_sha256"] for r in rows}) != len(rows)
                or checked["schema"] != "penny.owner-media-inspection/v1"
                or checked["status"] != "passed" or checked["full_decode"] is not True
                or checked["production_authorized"] is not False
                or [checked["width"], checked["height"]] != plan["output_size"]
                or plan["output_size"] != [1080,1920]
                or abs(checked["duration_ms"] - plan["frames"]*1000/24) > 100
                or any(row[key] is not False for row in (plan, result)
                       for key in ("owner_approved","publication_authorized"))):
            raise ValueError("Incompatible motion story evidence")
        # Verify retained per-scene inputs and exact joined PCM, even for
        # stories produced before a combined-audio hash was recorded.
        audio = read(directory/"narration.wav", 32*1024**2)
        with wave.open(BytesIO(audio),"rb") as joined:
            fmt = (2,2,48000,"NONE")
            if ((joined.getnchannels(),joined.getsampwidth(),joined.getframerate(),joined.getcomptype()) != fmt
                    or joined.getnframes() != plan["frames"]*2000):
                raise ValueError("Joined story audio format differs")
            for i,row in enumerate(rows,1):
                if row["scene"] != i or type(row["frames"]) is not int or row["frames"] <= 0:
                    raise ValueError("Invalid ordered scene")
                staged = {}
                for key, ext, bound in (("video","mp4",limit),("audio","wav",32*1024**2),
                                        ("captions","srt",65536)):
                    raw = read(directory/f"scene-{i:02d}.{ext}",bound)
                    if sha256(raw).hexdigest() != row[key+"_sha256"]:
                        raise ValueError("Staged story input differs: "+key)
                    staged[key] = raw
                with wave.open(BytesIO(staged["audio"]),"rb") as source:
                    if ((source.getnchannels(),source.getsampwidth(),source.getframerate(),source.getcomptype()) != fmt
                            or source.getnframes() != row["samples"]):
                        raise ValueError("Scene audio format differs")
                    pcm = source.readframes(row["samples"])
                    pad = row["frames"]*2000-row["samples"]
                    if len(pcm) != 4*row["samples"] or not 0 <= pad <= 2000:
                        raise ValueError("Invalid scene audio padding")
                    if joined.readframes(row["frames"]*2000) != pcm+b"\0"*(4*pad):
                        raise ValueError("Joined story audio differs")
        if sha256(read(directory/"captions.srt",65536)).hexdigest() != checked["captions_sha256"]:
            raise ValueError("Joined story captions differ")
        clip = read(directory/"preview.mp4",limit)
        if sha256(clip).hexdigest() != checked["video_sha256"] or clip[4:8] != b"ftyp":
            raise ValueError("Story video differs")
        return checked["video_sha256"],clip
    except Exception:
        logger.exception("Story preview verification failed")
        raise
