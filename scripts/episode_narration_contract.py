"""Exact source and cache identity for the existing Storyteller narrator."""
from hashlib import sha256
import json
import logging
from pathlib import Path

from scripts.audition_neural_voice import measure,PACKAGE
from scripts.qualify_storyteller import MODEL,REFERENCE_SHA,REFERENCE_TEXT
from scripts.master_opening_voice import validate_output
from scripts.remux_timed_subtitles import checked_bytes,require_digest

logger=logging.getLogger(__name__)
REVISION="37e955a1deb861c088ae5f3a67043185f3d1a60c"


def pinned_model(path):
    try:
        root=Path(path).resolve(strict=True)
        if (not root.is_dir() or root.name!=REVISION or root.parent.name!="snapshots"
                or root.parent.parent.name!="models--"+MODEL.replace("/","--")):
            raise ValueError("Expected exact previously qualified local Storyteller snapshot")
        return root
    except Exception:
        logger.exception("Storyteller snapshot refused")
        raise


def identity(story_hash,index,narration):
    return {"schema":"penny.private-scene-narration/v1","story_sha256":story_hash,
            "scene":index,"text_sha256":sha256(narration.encode("utf-8")).hexdigest(),
            "reference_sha256":REFERENCE_SHA,"model":MODEL,"model_revision":REVISION,
            "mlx_audio":PACKAGE,"native_accepted":False,"publication_authorized":False}


def verify_scene(root,expected,narration):
    try:
        root=Path(root)
        row=json.loads(checked_bytes(root/"report.json",65536))
        if any(row.get(k)!=v for k,v in expected.items()):
            raise ValueError("Cached scene identity differs")
        if checked_bytes(root/"narration.txt",16384)!=narration.encode("utf-8"):
            raise ValueError("Cached scene text differs")
        raw=checked_bytes(root/"raw.wav",8*1024*1024)
        require_digest(raw,row["raw"]["sha256"])
        if expected["scene"]==1 and narration==REFERENCE_TEXT:
            require_digest(raw,REFERENCE_SHA)
        if measure(root/"raw.wav")!=row["raw"]:
            raise ValueError("Cached raw voice measurement differs")
        mastered=checked_bytes(root/"speech/narration.wav",32*1024*1024)
        require_digest(mastered,row["mastered_sha256"])
        # The original mastered measurements are retained; avoid repeated
        # loudness inference or encoding. Verify duration and format via WAV.
        import wave
        with wave.open(str(root/"speech/narration.wav"),"rb") as wav:
            if ((wav.getnchannels(),wav.getsampwidth(),wav.getframerate(),wav.getcomptype())
                    !=(2,2,48000,"NONE") or wav.getnframes()!=row["mastered"]["samples"]):
                raise ValueError("Cached mastered WAV differs")
        script=json.loads(checked_bytes(root/"script.json",16384))
        if " ".join(script)!=" ".join(narration.split()):
            raise ValueError("Cached caption text differs")
        return row
    except Exception:
        logger.exception("Cached narration refused")
        raise
