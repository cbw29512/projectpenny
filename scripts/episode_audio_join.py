"""Join exact scene PCM and captions on the same frame-derived timeline."""
from hashlib import sha256
from io import BytesIO
import logging
from pathlib import Path
import wave

from scripts.inspect_private_video import cues
from scripts.remux_timed_subtitles import checked_bytes,require_digest

logger=logging.getLogger(__name__)


def stamp(ms):
    seconds,millis=divmod(ms,1000)
    minutes,seconds=divmod(seconds,60)
    hours,minutes=divmod(minutes,60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d},{millis:03d}"


def combine(rows,root,*,fps=30):
    try:
        if type(fps) is not int or fps not in (24,30):
            raise ValueError("Unsupported frame timeline")
        samples_per_frame=48000//fps
        offset,captions=0,[]
        with wave.open(str(root/"narration.wav"),"wb") as out:
            out.setparams((2,2,48000,0,"NONE","not compressed"))
            for row in rows:
                raw=checked_bytes(row["audio"],32*1024*1024)
                require_digest(raw,row["audio_sha256"])
                with wave.open(BytesIO(raw),"rb") as src:
                    if ((src.getnchannels(),src.getsampwidth(),src.getframerate(),src.getcomptype())
                            !=(2,2,48000,"NONE") or src.getnframes()!=row["samples"]):
                        raise ValueError("Scene PCM differs")
                    pcm=src.readframes(row["samples"])
                pad=row["frames"]*samples_per_frame-row["samples"]
                if len(pcm)!=row["samples"]*4 or not 0<=pad<=samples_per_frame:
                    raise ValueError("Invalid scene audio or frame padding")
                out.writeframesraw(pcm+b"\0"*(pad*4))
                raw=checked_bytes(row["captions"],65536)
                require_digest(raw,row["captions_sha256"])
                for start,end,text in cues(raw):
                    if end*48>row["frames"]*samples_per_frame:
                        raise ValueError("Caption extends past scene")
                    captions.append(f"{len(captions)+1}\n{stamp(offset*1000//48000+start)} --> "
                                    f"{stamp(offset*1000//48000+end)}\n{text}\n")
                offset+=row["frames"]*samples_per_frame
        payload="\n".join(captions).encode("utf-8")
        cues(payload,max_cues=3000)
        (root/"captions.srt").write_bytes(payload)
        return offset
    except Exception:
        logger.exception("Episode audio/caption join stopped")
        raise
