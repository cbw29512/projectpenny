"""Private rendered-frame QC using the existing resident vision observer."""
import argparse
from hashlib import sha256
import json
import logging
from pathlib import Path
import subprocess

from penny.qc.macbook_admission import worker_slot,MacBookSlotBusy
from scripts.assemble_private_episode import FF,MAX_EPISODE_BYTES
from scripts.inspect_animated_video import digest
from scripts.episode_scene_evidence import read
from scripts.remux_timed_subtitles import checked_bytes,require_digest
from scripts.local_visual_observer import observe
from scripts.video_visual_criteria import CRITERIA

logger=logging.getLogger(__name__)


def review(episode,scene_map,model_digest,output,*,apply=False):
    try:
        episode=Path(episode).resolve(strict=True)
        manifest=read(scene_map)
        source=read(episode/"report.json")
        video=episode/"episode.mp4"
        if (source["schema"]!="penny.private-episode-assembly/v1"
                or manifest["schema"]!="penny.private-episode-scene-map/v1"
                or source["story_sha256"]!=manifest["story_sha256"]
                or source["complete"] is not True or manifest["complete"] is not True
                or len(source["scenes"])!=len(manifest["scenes"])
                or source["full_decode"] is not True
                or source["native_accepted"] is not False
                or source["publication_authorized"] is not False
                or digest(video,max_bytes=MAX_EPISODE_BYTES)!=source["video_sha256"]):
            raise ValueError("Verified private episode required")
        require_digest(checked_bytes(episode/"captions.srt",65536),source["captions_sha256"])
        root=Path(output).resolve()
        rows=[]
        offset=0
        for scene,choice in zip(source["scenes"],manifest["scenes"]):
            edit=read(Path(choice["rendered"])/"edit.json")
            if scene["scene"]!=choice["scene"] or sum(s["frames"] for s in edit["shots"])!=scene["frames"]:
                raise ValueError("Rendered scene differs")
            # One midpoint frame for every scene. This is a sampled perceptual
            # check, not a claim to have watched all frames or heard narration.
            midpoint=scene["frames"]//2
            shot=next(s for s in edit["shots"] if s["start_frame"]<=midpoint<s["start_frame"]+s["frames"])
            art=Path(choice["prepared"])/shot["image"]
            require_digest(checked_bytes(art,8*1024*1024),shot["image_sha256"])
            rows.append({"scene":scene["scene"],"frame":offset+midpoint,
                         "shot":shot["shot"],"artwork":str(art.resolve()),
                         "artwork_sha256":shot["image_sha256"]})
            offset+=scene["frames"]
        if offset!=source["frames"]:
            raise ValueError("Episode frame timeline differs")
        result={"schema":"penny.private-episode-frame-review/v1","video_sha256":source["video_sha256"],
                "model_digest":model_digest,"coverage":"one_midpoint_frame_per_scene",
                "scenes":[],"complete":False,"all_samples_pass":False,"deferred":False,
                "native_accepted":False,"review_authenticated":False,"publication_authorized":False}
        if not apply:
            return {**result,"planned_samples":len(rows)}
        root.mkdir(mode=0o700,exist_ok=True)
        def save():
            temp=root/"report.tmp"
            temp.write_text(json.dumps(result,indent=2))
            temp.replace(root/"report.json")
        for row in rows:
            folder=root/f"scene-{row['scene']:02d}"
            expected={**row,"video_sha256":source["video_sha256"],"model_digest":model_digest}
            if folder.exists():
                observation=read(folder/"observation.json")
                if observation["input"]!=expected:
                    raise ValueError("Cached sample input differs")
                require_digest(checked_bytes(folder/"frame.png",8*1024*1024),observation["frame_sha256"])
            else:
                try:
                    with worker_slot("qc"):
                        folder.mkdir(mode=0o700)
                        frame=folder/"frame.png"
                        subprocess.run([FF,"-nostdin","-v","error","-n","-ss",
                                        f"{row['frame']/30:.9f}","-i",str(video),
                                        "-frames:v","1","-vf","scale=960:540",str(frame)],
                                       check=True,timeout=60)
                        frame_sha=sha256(checked_bytes(frame,8*1024*1024)).hexdigest()
                        entry={"images":[{"role":"candidate","path":str(frame),"sha256":frame_sha},
                                         {"role":"reference","path":row["artwork"],"sha256":row["artwork_sha256"]}]}
                        brief={"instructions":"Independently compare the actual rendered frame with its retained artwork. Camera zoom and letterboxing may be intentional. Inspect the pixels, not filenames. Return every required criterion; report a concrete correction for failures.",
                               "context":{"shot":row["shot"],"criteria":{
                                   "identity":"Visible characters match reference",
                                   "wardrobe":"Visible clothes match reference",
                                   "environment":"Setting remains coherent",
                                   "props_action":"Important visible story elements remain legible",
                                   "composition":"No disruptive crop, stretch or clipping",
                                   "anatomy":"No newly distorted visible anatomy",
                                   "style":"Consistent visual style and acceptable image fidelity",
                                   "unwanted_text":"No new unwanted text, watermark or logo"}}}
                        findings=observe(brief,entry,model_digest,model="penny:latest",
                                         resident_context=131072,fast=True)
                        observation={"input":expected,"frame_sha256":frame_sha,"findings":findings}
                        (folder/"observation.json").write_text(json.dumps(observation,indent=2))
                except MacBookSlotBusy:
                    result["deferred"]=True
                    save()
                    return result
            checks=observation["findings"]["criteria"]
            if set(checks)!=set(CRITERIA) or any(c["status"] not in ("pass","fail","blocked")
                                               or not c["observation"].strip() for c in checks.values()):
                raise ValueError("Invalid sampled review evidence")
            result["scenes"].append(observation)
            save()
        if digest(video,max_bytes=MAX_EPISODE_BYTES)!=source["video_sha256"]:
            raise ValueError("Final episode changed during review")
        result["complete"]=True
        result["all_samples_pass"]=all(c["status"]=="pass" for o in result["scenes"]
                                       for c in o["findings"]["criteria"].values())
        save()
        return result
    except Exception:
        logger.exception("Rendered episode sample review stopped")
        raise


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("episode","scene_map","model_digest","output"):
        parser.add_argument(name)
    parser.add_argument("--apply",action="store_true")
    a=parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    print(json.dumps(review(a.episode,a.scene_map,a.model_digest,a.output,apply=a.apply),indent=2))
