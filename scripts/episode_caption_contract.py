"""Verify existing scene transcription evidence against exact narration bytes."""
from hashlib import sha256
import json
import logging
from pathlib import Path
import wave

from scripts.local_narration_captions import read_segments
from scripts.remux_timed_subtitles import checked_bytes,require_digest
from scripts.reuse_mpt_subtitles import validate,REV
from scripts.caption_timing import normalize

logger=logging.getLogger(__name__)
MODEL_SHA="62b2a45b05ee59acb4a5341b33ee35e041395d378d418a18acfe4c9e768ee37a"


def model_identity(path):
    try:
        root=Path(path).resolve(strict=True)
        for name in ("config.json","tokenizer.json"):
            checked_bytes(root/name,8*1024*1024)
        model=root/"model.bin"
        if model.is_symlink() or not model.is_file() or not 0<model.stat().st_size<=1024**3:
            raise ValueError("Expected qualified local Whisper model")
        digest=sha256()
        with model.open("rb") as stream:
            for block in iter(lambda:stream.read(1024*1024),b""):
                digest.update(block)
        if digest.hexdigest()!=MODEL_SHA:
            raise ValueError("Whisper model identity differs")
        return root
    except Exception:
        logger.exception("Episode subtitle model refused")
        raise


def verify_captions(scene,voice,timed,model):
    try:
        scene,timed=Path(scene),Path(timed)
        report=json.loads(checked_bytes(timed/"report.json",65536))
        if (report["schema"]!="penny.private-timed-subtitles/v1"
                or report["backend_revision"]!=REV or report["faster_whisper"]!="1.1.0"
                or Path(report["model_path"]).resolve(strict=True)!=model
                or report["native_accepted"] is not False
                or report["publication_authorized"] is not False
                or report["audio_sha256"]!=voice["mastered_sha256"]):
            raise ValueError("Caption evidence does not bind exact scene voice")
        audio=scene/"speech/narration.wav"
        require_digest(checked_bytes(audio,32*1024*1024),voice["mastered_sha256"])
        with wave.open(str(audio),"rb") as src:
            duration=round(src.getnframes()*1000/src.getframerate())
        if report["duration_ms"]!=duration:
            raise ValueError("Caption duration differs from scene voice")
        text=" ".join(read_segments(scene/"script.json"))
        raw=checked_bytes(timed/"transcribed.srt",65536)
        corrected=checked_bytes(timed/"captions.srt",65536)
        require_digest(raw,report["raw_sha256"])
        require_digest(corrected,report["caption_sha256"])
        if "timing_normalization" in report:
            evidence=report["timing_normalization"]
            if evidence["schema"]!="penny.zero-cue-join/v1":
                raise ValueError("Unknown caption timing normalization")
            observed=checked_bytes(timed/"observed.srt",65536)
            require_digest(observed,evidence["observed_sha256"])
            if normalize(observed)!=raw or observed==raw:
                raise ValueError("Normalized caption timing differs from observed evidence")
        validate(raw,text,duration)
        if len(validate(corrected,text,duration))!=report["cues"]:
            raise ValueError("Corrected cue count differs")
        return {"scene":voice["scene"],"audio_sha256":voice["mastered_sha256"],
                "text_sha256":voice["text_sha256"],"duration_ms":duration,
                "captions_sha256":report["caption_sha256"],"cues":report["cues"],
                "directory":str(timed.resolve()),
                "report_sha256":sha256(checked_bytes(timed/"report.json",65536)).hexdigest(),
                "transcript_verified":True,"perceptual_approved":False,
                "native_accepted":False,"publication_authorized":False}
    except Exception:
        logger.exception("Scene caption evidence refused")
        raise
