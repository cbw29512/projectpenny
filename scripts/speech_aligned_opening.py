"""Map existing speech-derived cue boundaries to explicit story beats."""
from hashlib import sha256
import json
import logging
from pathlib import Path
import re
import wave

from scripts.cinematic_shot_graph import load_plan
from scripts.local_narration_captions import read_segments
from scripts.remux_timed_subtitles import checked_bytes, require_digest
from scripts.reuse_mpt_subtitles import validate, words, REV

logger=logging.getLogger(__name__)
FPS=30


def align(shots, cues, duration_ms, *, final_frames=None):
    try:
        # Whole cues must match the story beat exactly. Never invent a timestamp
        # inside a cue; if a cue spans beats, require finer transcription.
        cursor, boundaries, result=0,[0],[]
        for index,shot in enumerate(shots):
            wanted=words(shot["beat"])
            observed=[]
            first=cursor
            while cursor<len(cues) and len(observed)<len(wanted):
                observed.extend(words(cues[cursor][2]))
                cursor+=1
            if not wanted or observed!=wanted or cursor==first:
                raise ValueError("Cannot align whole observed cues to shot "+shot["id"])
            if index:
                boundaries.append(cues[first][0])
        if cursor!=len(cues):
            raise ValueError("Unused narration cues")
        boundaries.append(duration_ms)
        frames=[(ms*FPS+500)//1000 for ms in boundaries[:-1]]
        frames.append((duration_ms*FPS+999)//1000 if final_frames is None else final_frames)
        for i,shot in enumerate(shots):
            count=frames[i+1]-frames[i]
            if not FPS//2<=count<=FPS*30:
                raise ValueError("Shot duration outside private trial budget")
            result.append({"shot":shot["id"],"start_ms":boundaries[i],
                           "end_ms":boundaries[i+1],"start_frame":frames[i],
                           "frames":count,"zoom_seconds":(count+FPS-1)//FPS})
        return result
    except Exception:
        logger.exception("Speech-to-shot alignment refused")
        raise


def build(plan_path, prepared, timed, *, scene=1):
    try:
        prepared,timed=Path(prepared),Path(timed)
        plan=load_plan(plan_path)
        if type(scene) is not int or scene<1:
            raise ValueError("Invalid scene index")
        shots=[s for s in plan["shots"] if s["scene"]==scene]
        if not shots:
            raise ValueError("No planned shots for scene")
        script=" ".join(read_segments(prepared/"script.json"))
        if words(" ".join(s["beat"] for s in shots))!=words(script):
            raise ValueError("Story beats differ from exact narration script")
        prep_raw=checked_bytes(prepared/"report.json",65536)
        prep=json.loads(prep_raw)
        if prep["schema"]!="penny.private-opening-assembly/v1":
            raise ValueError("Expected prepared opening assets")
        report_raw=checked_bytes(timed/"report.json",65536)
        report=json.loads(report_raw)
        if (report["schema"]!="penny.private-timed-subtitles/v1"
                or report["backend_revision"]!=REV or report["faster_whisper"]!="1.1.0"):
            raise ValueError("Incorrect subtitle evidence")
        audio=prepared/"speech/narration.wav"
        require_digest(checked_bytes(audio,64*1024*1024),report["audio_sha256"])
        with wave.open(str(audio),"rb") as src:
            samples,rate=src.getnframes(),src.getframerate()
            duration=round(samples*1000/rate)
        if duration!=report["duration_ms"] or not 1000<=duration<=180000:
            raise ValueError("Narration duration differs")
        raw=checked_bytes(timed/"transcribed.srt",65536)
        final=checked_bytes(timed/"captions.srt",65536)
        require_digest(raw,report["raw_sha256"])
        require_digest(final,report["caption_sha256"])
        rows=align(shots,validate(raw,script,duration),duration,
                   final_frames=(samples*FPS+rate-1)//rate)
        if len(validate(final,script,duration))!=report["cues"]:
            raise ValueError("Corrected caption count differs")
        if len(prep["images"])!=len(rows):
            raise ValueError("Missing prepared images")
        for index,(row,image) in enumerate(zip(rows,prep["images"]),1):
            if not re.fullmatch(re.escape(f"{index:02d}-"+row["shot"])+r"-[12]\.png",image["file"]):
                raise ValueError("Prepared image order differs from shot plan")
            require_digest(checked_bytes(prepared/image["file"],32*1024*1024),image["sha256"])
            row.update(image=image["file"],image_sha256=image["sha256"])
        return {**({"scene":scene} if scene!=1 else {}),"schema":"penny.speech-aligned-opening/v1","fps":FPS,"duration_ms":duration,
                "plan_sha256":sha256(Path(plan_path).read_bytes()).hexdigest(),
                "prepared_report_sha256":sha256(prep_raw).hexdigest(),
                "subtitle_report_sha256":sha256(report_raw).hexdigest(),
                "audio_sha256":report["audio_sha256"],"caption_sha256":report["caption_sha256"],
                "shots":rows,"native_accepted":False,"publication_authorized":False}
    except Exception:
        logger.exception("Aligned opening evidence refused")
        raise
