"""Reconcile private scene renders with the episode voice and caption checkpoints."""
from hashlib import sha256
import json
import logging
from pathlib import Path

from scripts.animated_story_contract import story
from scripts.episode_narration_contract import identity,verify_scene
from scripts.episode_caption_contract import model_identity,verify_captions,MODEL_SHA
from scripts.speech_aligned_opening import build
from scripts.inspect_private_video import inspect
from scripts.remux_timed_subtitles import checked_bytes,require_digest

logger=logging.getLogger(__name__)


def read(path):
    return json.loads(checked_bytes(path,262144))


def reconcile(storyboard,narration,captions,model,manifest):
    try:
        data=story(storyboard)
        digest=sha256(Path(storyboard).read_bytes()).hexdigest()
        count=len(data["scenes"])
        narration,captions=Path(narration),Path(captions)
        voices=read(narration/"report.json")
        subtitles=read(captions/"report.json")
        choices=read(manifest)
        for row,schema in ((voices,"penny.private-episode-narration/v1"),
                           (subtitles,"penny.private-episode-captions/v1")):
            if (row["schema"]!=schema or row["story_sha256"]!=digest
                    or row["scene_count"]!=count or len(row["scenes"])!=count
                    or row["complete"] is not True or row["deferred"] is not False
                    or row["native_accepted"] is not False
                    or row["publication_authorized"] is not False):
                raise ValueError("Incomplete episode source evidence")
        require_digest(checked_bytes(narration/"report.json",262144),
                       subtitles["narration_report_sha256"])
        if (subtitles["model_sha256"]!=MODEL_SHA
                or choices["schema"]!="penny.private-episode-scene-map/v1"
                or choices["story_sha256"]!=digest
                or choices["complete"] is not True or choices["deferred"] is not False
                or choices["held"]!=[] or choices["native_accepted"] is not False
                or choices["publication_authorized"] is not False
                or [row["scene"] for row in choices["scenes"]]!=list(range(1,count+1))):
            raise ValueError("Episode scene map differs from storyboard")
        model=model_identity(model)
        result=[]
        for index,scene in enumerate(data["scenes"],1):
            folder=narration/f"scene-{index:02d}"
            text=scene["narration"]
            voice=verify_scene(folder,identity(digest,index,text),text)
            if voice!=voices["scenes"][index-1]:
                raise ValueError("Voice checkpoint differs")
            cap=subtitles["scenes"][index-1]
            timed=Path(cap["directory"])
            if verify_captions(folder,voice,timed,model)!=cap:
                raise ValueError("Caption checkpoint differs")
            choice=choices["scenes"][index-1]
            plan,prepared,rendered=map(Path,(choice["plan"],choice["prepared"],choice["rendered"]))
            edit=build(plan,prepared,timed,scene=index)
            if (edit["audio_sha256"]!=voice["mastered_sha256"]
                    or edit["caption_sha256"]!=cap["captions_sha256"]):
                raise ValueError("Scene render uses different audio or captions")
            actual_edit=checked_bytes(rendered/"edit.json",65536)
            if json.loads(actual_edit)!=edit:
                raise ValueError("Scene render edit differs")
            report=read(rendered/"report.json")
            require_digest(actual_edit,report["edit_sha256"])
            frames=sum(s["frames"] for s in edit["shots"])
            if (report["schema"]!="penny.speech-aligned-preview/v1"
                    or report["frames"]!=frames or report["native_accepted"] is not False
                    or report["publication_authorized"] is not False):
                raise ValueError("Scene report differs")
            video=rendered/"preview.mp4"
            observed=inspect(video,timed/"captions.srt",aspect="16:9",
                             binary_dir="/opt/homebrew/bin",narration=folder/"speech/narration.wav")
            if any(report[k]!=v for k,v in observed.items() if k!="schema"):
                raise ValueError("Scene technical evidence differs")
            samples=voice["mastered"]["samples"]
            if type(samples) is not int or not 0<=frames*1600-samples<=1600:
                raise ValueError("Scene frame budget must cover narration within one frame")
            result.append({"scene":index,"video":str(video.resolve()),
                           "video_sha256":report["video_sha256"],"frames":frames,
                           "samples":samples,"audio":str((folder/"speech/narration.wav").resolve()),
                           "audio_sha256":voice["mastered_sha256"],
                           "captions":str((timed/"captions.srt").resolve()),
                           "captions_sha256":cap["captions_sha256"]})
        return digest,result
    except Exception:
        logger.exception("Episode scene evidence refused")
        raise
