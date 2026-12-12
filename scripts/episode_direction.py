"""Project explicit visual direction onto measured narration cue groups."""
import json
import logging
from pathlib import Path

from scripts.speech_aligned_opening import align
from scripts.reuse_mpt_subtitles import validate
from scripts.remux_timed_subtitles import checked_bytes

logger=logging.getLogger(__name__)


def direction(data,path):
    try:
        spec=json.loads(checked_bytes(path,65536))
        rows=spec["scenes"]
        if (spec["schema"]!="penny.episode-direction/v1" or spec["title"]!=data["title"]
                or [r["scene"] for r in rows]!=list(range(2,len(data["scenes"])+1))
                or [r["narration"] for r in rows]!=[s["narration"] for s in data["scenes"][1:]]):
            raise ValueError("Visual direction must cover exact storyboard")
        for row in rows:
            if (type(row["maya"]) is not bool or any(type(row[k]) is not str
                    or not 1<=len(row[k])<=1000 for k in ("wide","detail"))):
                raise ValueError("Missing explicit visual direction")
        return rows
    except Exception:
        logger.exception("Episode direction refused")
        raise


def project(old,scene,spec,timed,narration,duration):
    try:
        cues=validate(checked_bytes(Path(timed)/"transcribed.srt",65536),narration,duration)
        cuts=[i for i in range(1,len(cues)) if 500<=cues[i][0]<=duration-500
              and cues[i][0]<=30000 and duration-cues[i][0]<=30000]
        if not cuts:
            raise ValueError("No valid two-shot split; finer narration cues required")
        cut=min(cuts,key=lambda i:abs(cues[i][0]-duration/2))
        shots=[]
        for j,(group,prompt) in enumerate(zip((cues[:cut],cues[cut:]),
                                               (spec["wide"],spec["detail"])),1):
            shots.append({"id":f"{scene:02d}-view-{j}","scene":scene,
                          "beat":" ".join(c[2].replace("\n"," ") for c in group),
                          "prompt":prompt,"motion":"gentle camera push-in",
                          "subject_motion":"Static illustration with camera motion only",
                          "character_visible":spec["maya"],"correction":""})
        align(shots,cues,duration)
        anchor=next(s for s in old["shots"] if s["id"]==old["anchor_shot"])
        return {"schema":"penny.video-shot-plan/v2","status":"candidate",
                "episode":old["episode"],"style":old["style"],
                "character":{"id":old["character"]["id"],
                   "description":"Maya, adult woman, warm brown skin, shoulder-length dark curly hair, expressive dark eyes; preserve face and hairstyle. Follow explicit scene wardrobe."},
                "anchor_shot":old["anchor_shot"],
                "continuity":"Master reference establishes Maya's identity and art style only. Use stated new setting, wardrobe and lighting.",
                "shots":[anchor,*shots]}
    except Exception:
        logger.exception("Continuation shot projection refused")
        raise
