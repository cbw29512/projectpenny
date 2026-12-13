"""Wire complete episode scene production through existing renderers and QC."""
import argparse
from hashlib import sha256
import json
import logging
from pathlib import Path
import subprocess

from penny.qc.macbook_admission import worker_slot,MacBookSlotBusy
from scripts.animated_story_contract import story
from scripts.episode_narration_contract import identity,verify_scene
from scripts.episode_caption_contract import verify_captions,model_identity
from scripts.episode_scene_evidence import read
from scripts.continuation_artwork_contract import anchor_source,stage_anchor
from scripts.continuation_shot_art import shot_art
from scripts.episode_direction import direction,project
from scripts.speech_aligned_opening import align
from scripts.reuse_mpt_subtitles import validate
from scripts.remux_timed_subtitles import checked_bytes
from scripts.prepare_episode_scene import prepare
from scripts.mlx_retained_opening import retained
from scripts.mlx_resident_monitor import AdmissionDeferred
from scripts.selected_shot_artwork import selected

logger=logging.getLogger(__name__)


def run(storyboard,directions,opening,originals,reviews,batch,first,second,
        narration,captions,whisper,mlx,checkpoint,mpt,mpt_python,output,*,apply=False):
    try:
        data=story(storyboard)
        story_hash=sha256(Path(storyboard).read_bytes()).hexdigest()
        specs=direction(data,directions)
        old,anchor_batch,anchor_raw=anchor_source(opening,originals,reviews)
        opening_rows=retained(opening,originals,reviews,batch,retained_shot="02-phone",
                              retained_first=first,retained_second=second)
        narration,captions=Path(narration),Path(captions)
        voices,caps=read(narration/"report.json"),read(captions/"report.json")
        count=len(data["scenes"])
        for report,schema in ((voices,"penny.private-episode-narration/v1"),
                              (caps,"penny.private-episode-captions/v1")):
            if (report["schema"]!=schema or report["story_sha256"]!=story_hash
                    or report["scene_count"]!=count or report["complete"] is not True
                    or report["deferred"] is not False or len(report["scenes"])!=count
                    or report["native_accepted"] is not False
                    or report["publication_authorized"] is not False):
                raise ValueError("Complete episode voice and captions required")
        if sha256((narration/"report.json").read_bytes()).hexdigest()!=caps["narration_report_sha256"]:
            raise ValueError("Caption source narration differs")
        model=model_identity(whisper)
        inputs=[]
        for index,scene in enumerate(data["scenes"],1):
            folder=narration/f"scene-{index:02d}"
            voice=verify_scene(folder,identity(story_hash,index,scene["narration"]),scene["narration"])
            cap=caps["scenes"][index-1]
            timed=Path(cap["directory"])
            if voice!=voices["scenes"][index-1] or verify_captions(folder,voice,timed,model)!=cap:
                raise ValueError("Episode speech checkpoint differs")
            if index==1:
                observed=validate(checked_bytes(timed/"transcribed.srt",65536),
                                  scene["narration"],cap["duration_ms"])
                align([s for s in old["shots"] if s["scene"]==1],observed,cap["duration_ms"],
                      final_frames=(voice["mastered"]["samples"]+1599)//1600)
                plan=None
            else:
                plan=project(old,index,specs[index-2],timed,scene["narration"],cap["duration_ms"])
            inputs.append((index,folder,voice,timed,plan))
        result={"schema":"penny.private-episode-scene-map/v1","story_sha256":story_hash,
                "scenes":[],"held":[],"complete":False,"deferred":False,
                "native_accepted":False,"publication_authorized":False}
        if not apply:
            return {**result,"planned_scenes":count}
        root=Path(output).resolve()
        root.mkdir(mode=0o700,exist_ok=True)
        def save():
            temp=root/"report.tmp"
            temp.write_text(json.dumps(result,indent=2))
            temp.replace(root/"report.json")
        for index,voice_root,voice,timed,plan_data in inputs:
            scene_root=root/f"scene-{index:02d}"
            scene_root.mkdir(mode=0o700,exist_ok=True)
            if index==1:
                plan=Path(opening).resolve()
                rows=opening_rows
            else:
                plan=scene_root/"plan.json"
                raw=json.dumps(plan_data,indent=2).encode("utf-8")
                if plan.exists():
                    if plan.read_bytes()!=raw:
                        raise ValueError("Cached scene plan differs")
                else:
                    plan.write_bytes(raw)
                anchor=stage_anchor(plan,scene_root/"anchor",old,anchor_batch,anchor_raw)
                rows=[]
                try:
                    for offset,s in enumerate(plan_data["shots"][1:]):
                        shot=s["id"]
                        art,decision=shot_art(plan,shot,anchor,anchor_batch,checkpoint,mlx,
                                              scene_root/shot,217301+index*10+offset*3)
                        if decision["action"]!="retain_candidate":
                            result["held"].append({"scene":index,"shot":shot,"decision":decision})
                        else:
                            rows.append((shot,selected(plan,art,shot,decision["sha256"]),decision))
                except (AdmissionDeferred,MacBookSlotBusy):
                    result["deferred"]=True
                    save()
                    return result
                if len(rows)!=len(plan_data["shots"])-1:
                    save()
                    continue
            prepared,rendered=scene_root/"prepared",scene_root/"rendered"
            edit=prepare(plan,index,voice_root,voice,timed,rows,prepared)
            if not rendered.exists():
                try:
                    with worker_slot("penny"):
                        subprocess.run([str(mpt_python),"-m","scripts.render_speech_aligned_opening",
                                        str(mpt),str(plan),str(prepared),str(timed),str(rendered),
                                        "--scene",str(index)],check=True,timeout=900)
                except MacBookSlotBusy:
                    result["deferred"]=True
                    save()
                    return result
            if read(rendered/"edit.json")!=edit or not (rendered/"report.json").is_file():
                raise ValueError("Partial or mismatched scene render")
            result["scenes"].append({"scene":index,"plan":str(plan),"prepared":str(prepared),
                                     "rendered":str(rendered)})
            save()
        result["complete"]=len(result["scenes"])==count and not result["held"]
        save()
        return result
    except Exception:
        logger.exception("Episode scene production stopped; preserve checkpoints")
        raise


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("storyboard","directions","opening","originals","reviews","batch","first","second",
                 "narration","captions","whisper","mlx","checkpoint","mpt","mpt_python","output"):
        parser.add_argument(name)
    parser.add_argument("--apply",action="store_true")
    a=parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    print(json.dumps(run(**vars(a)),indent=2))
