"""Project explicit visual direction onto measured narration cue groups."""
import json
import logging
from pathlib import Path

from scripts.speech_aligned_opening import align
from scripts.reuse_mpt_subtitles import validate
from scripts.remux_timed_subtitles import checked_bytes

logger=logging.getLogger(__name__)


def direction(data,path,*,successor=False):
    try:
        spec=json.loads(checked_bytes(path,65536))
        rows=spec["scenes"]
        start=1 if successor else 2
        schema="penny.episode-direction/v2" if successor else "penny.episode-direction/v1"
        if (spec["schema"]!=schema or spec["title"]!=data["title"]
                or [r["scene"] for r in rows]!=list(range(start,len(data["scenes"])+1))
                or [r["narration"] for r in rows]!=[s["narration"] for s in data["scenes"][start-1:]]):
            raise ValueError("Visual direction must cover exact storyboard")
        for row in rows:
            if (type(row["maya"]) is not bool or any(type(row[k]) is not str
                    or not 1<=len(row[k])<=1000 for k in ("wide","detail"))):
                raise ValueError("Missing explicit visual direction")
        return rows
    except Exception:
        logger.exception("Episode direction refused")
        raise


def project(old,scene,spec,timed,narration,duration,*,successor_title=None):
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
        if successor_title is not None:
            # A reference-only shot must never be included in scene-one rendering.
            # The story contract allows at most 50 actual scenes.
            anchor={**anchor,"scene":51}
        return {"schema":"penny.video-shot-plan/v2","status":"candidate",
                "episode":old["episode"] if successor_title is None else successor_title,"style":old["style"],
                "character":{"id":old["character"]["id"],
                   "description":"Maya, adult woman, warm brown skin, shoulder-length dark curly hair, expressive dark eyes; preserve face and hairstyle. Follow explicit scene wardrobe."},
                "anchor_shot":old["anchor_shot"],
                "continuity":"Master reference establishes Maya's identity and art style only. Use stated new setting, wardrobe and lighting.",
                "shots":[anchor,*shots]}
    except Exception:
        logger.exception("Continuation shot projection refused")
        raise
