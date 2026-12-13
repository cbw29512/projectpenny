"""Reuse installed MoneyPrinterTurbo Whisper subtitles without re-rendering.

Owner-only private trial. Explicit local model, no model download or release.
"""
import argparse
from hashlib import sha256
from importlib.metadata import version
import json
import logging
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import wave

if __package__:
    from .inspect_private_video import cues
    from .caption_timing import normalize
    from .local_narration_captions import read_segments
else:
    from inspect_private_video import cues
    from scripts.caption_timing import normalize
    from local_narration_captions import read_segments

logger = logging.getLogger(__name__)
REV = "eebdcbc7eaa3fe9b9a1c6df1d2f7cc9a3a381375"


def words(text):
    # Upstream sentence segmentation removes punctuation. Compare words
    # without allowing corrections to disguise missing spoken content.
    return re.findall(r"[^\W_]+(?:['’][^\W_]+)*", text.casefold().replace("’", "'"))


def validate(raw, script, duration_ms):
    try:
        rows = cues(raw)
        if (len(rows) < 2 or rows[-1][1] > duration_ms+2
                or words(" ".join(row[2] for row in rows)) != words(script)):
            raise ValueError("Caption coverage, transcript or duration differs")
        return rows
    except Exception:
        logger.exception("Timed subtitle evidence refused")
        raise


def generate(source, speech, script_path, model_path, output):
    try:
        source, speech, model_path = [Path(p).resolve(strict=True)
                                      for p in (source,speech,model_path)]
        if not model_path.is_dir() or not all(
            (model_path/name).is_file() for name in ("model.bin","config.json","tokenizer.json")
        ):
            raise ValueError("Explicit complete local Whisper model required")
        head=subprocess.check_output(["git","-C",str(source),"rev-parse","HEAD"],text=True).strip()
        dirty=subprocess.check_output(["git","-C",str(source),"status","--porcelain",
                                      "--untracked-files=no"],text=True)
        if head!=REV or dirty or version("faster-whisper")!="1.1.0":
            raise ValueError("Pinned installed subtitle backend required")
        script=" ".join(read_segments(script_path))
        audio=speech/"narration.wav"
        if audio.is_symlink() or not audio.is_file() or audio.stat().st_size>64*1024*1024:
            raise ValueError("Unsafe narration")
        with wave.open(str(audio),"rb") as src:
            seconds=src.getnframes()/src.getframerate()
        if not 1<=seconds<=180:
            raise ValueError("Narration outside private trial bounds")
        before=sha256(audio.read_bytes()).hexdigest()
        root=Path(output).resolve()
        root.mkdir(mode=0o700,exist_ok=False)
        runtime=root/"runtime"
        runtime.mkdir()
        (runtime/"config.toml").write_text(
            '[app]\nffmpeg_path = "/opt/homebrew/bin/ffmpeg"\n'
            'upload_post_auto_upload = false\nenable_redis = false\n')
        os.environ.update(MPT_HOME=str(runtime),HF_HUB_OFFLINE="1",
                          TRANSFORMERS_OFFLINE="1")
        sys.path.insert(0,str(source))
        from app.services import subtitle
        from faster_whisper import WhisperModel
        # Inject the explicitly local model into the existing upstream
        # subtitle engine; prevent its default remote model resolution.
        subtitle.model=WhisperModel(str(model_path),device="cpu",compute_type="int8",
                                    local_files_only=True)
        raw=root/"transcribed.srt"
        subtitle.create(str(audio),str(raw),word_level=False)
        observed=raw.read_bytes()
        raw_bytes=normalize(observed)
        validate(raw_bytes,script,round(seconds*1000))
        if raw_bytes!=observed:
            (root/"observed.srt").write_bytes(observed)
            raw.write_bytes(raw_bytes)
        corrected=root/"captions.srt"
        shutil.copyfile(raw,corrected)
        subtitle.correct(str(corrected),script)
        final=corrected.read_bytes()
        rows=validate(final,script,round(seconds*1000))
        if sha256(audio.read_bytes()).hexdigest()!=before:
            raise ValueError("Narration changed during caption trial")
        result={"schema":"penny.private-timed-subtitles/v1",
                "backend_revision":REV,"faster_whisper":"1.1.0",
                "model_path":str(model_path),"audio_sha256":before,
                "raw_sha256":sha256(raw_bytes).hexdigest(),
                "caption_sha256":sha256(final).hexdigest(),
                "cues":len(rows),"duration_ms":round(seconds*1000),
                "perceptual_review":"not_run","native_accepted":False,
                "publication_authorized":False}
        if raw_bytes!=observed:
            result["timing_normalization"]={"schema":"penny.zero-cue-join/v1",
                   "observed_sha256":sha256(observed).hexdigest()}
        (root/"report.json").write_text(json.dumps(result,indent=2))
        return result
    except Exception:
        logger.exception("Local upstream subtitle trial stopped; retain evidence")
        raise


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("source","speech","script","model","output"):
        parser.add_argument(name)
    args=parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    print(json.dumps(generate(args.source,args.speech,args.script,args.model,args.output),indent=2))
