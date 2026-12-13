"""Reuse qualified local Whisper scene-by-scene; no rendering or publication."""
import argparse
from hashlib import sha256
import json
import logging
from pathlib import Path
import subprocess
import sys

from penny.qc.macbook_admission import worker_slot,MacBookSlotBusy
from scripts.animated_story_contract import story
from scripts.episode_narration_contract import identity,verify_scene
from scripts.episode_caption_contract import model_identity,verify_captions,MODEL_SHA
from scripts.remux_timed_subtitles import checked_bytes
from scripts.caption_recovery import archive_incomplete,archive_timing_failure
from scripts.local_narration_captions import read_segments

logger=logging.getLogger(__name__)


def run(storyboard,narration,source,model,output,*,opening_timed=None,apply=False):
    try:
        data=story(storyboard)
        story_hash=sha256(Path(storyboard).read_bytes()).hexdigest()
        narration=Path(narration).resolve(strict=True)
        voice_report=json.loads(checked_bytes(narration/"report.json",262144))
        if (voice_report["schema"]!="penny.private-episode-narration/v1"
                or voice_report["story_sha256"]!=story_hash
                or voice_report["scene_count"]!=len(data["scenes"])
                or voice_report["complete"] is not True
                or voice_report["deferred"] is not False
                or voice_report["native_accepted"] is not False
                or voice_report["publication_authorized"] is not False
                or len(voice_report["scenes"])!=len(data["scenes"])):
            raise ValueError("Complete exact episode narration required")
        # Verify all cached voice bytes before transcribing anything.
        voices=[]
        for index,scene in enumerate(data["scenes"],1):
            folder=narration/f"scene-{index:02d}"
            text=scene["narration"]
            row=verify_scene(folder,identity(story_hash,index,text),text)
            if row!=voice_report["scenes"][index-1]:
                raise ValueError("Episode narration checkpoint differs")
            voices.append((folder,row))
        model=model_identity(model)
        root=Path(output).resolve()
        root.mkdir(mode=0o700,exist_ok=True)
        result={"schema":"penny.private-episode-captions/v1","story_sha256":story_hash,
                "narration_report_sha256":sha256(checked_bytes(narration/"report.json",262144)).hexdigest(),
                "model_sha256":MODEL_SHA,"scene_count":len(voices),"scenes":[],
                "complete":False,"deferred":False,
                "native_accepted":False,"publication_authorized":False}
        def checkpoint():
            temp=root/"report.tmp"
            temp.write_text(json.dumps(result,indent=2))
            temp.replace(root/"report.json")
        for folder,voice in voices:
            index=voice["scene"]
            target=root/f"scene-{index:02d}"
            try:
                if index==1 and opening_timed is not None:
                    # Exact reuse only; no approximate waveform matching.
                    row=verify_captions(folder,voice,opening_timed,model)
                elif target.is_symlink():
                    raise ValueError("Unsafe caption directory")
                elif (target/"report.json").exists() or (target/"report.json").is_symlink():
                    row=verify_captions(folder,voice,target,model)
                elif not apply:
                    row={"scene":index,"state":"pending" if not target.exists() else "incomplete"}
                else:
                    with worker_slot("qc"):
                        # Recheck after admission; another cooperative worker
                        # might have completed the output before this lock.
                        if (target/"report.json").exists() or (target/"report.json").is_symlink():
                            row=verify_captions(folder,voice,target,model)
                        else:
                            if target.exists() or target.is_symlink():
                                archived=target.with_name(target.name+".incomplete-1")
                                if archived.exists() or archived.is_symlink():
                                    archive_timing_failure(target," ".join(read_segments(folder/"script.json")),
                                                           round(voice["mastered"]["samples"]/48))
                                else:
                                    archive_incomplete(target)
                            # Reuse the same installed backend and model.
                            subprocess.run([sys.executable,"-m","scripts.reuse_mpt_subtitles",
                                            str(source),str(folder/"speech"),str(folder/"script.json"),
                                            str(model),str(target)],check=True,timeout=600)
                            row=verify_captions(folder,voice,target,model)
            except MacBookSlotBusy:
                result["deferred"]=True
                checkpoint()
                return result
            except Exception:
                result["scenes"].append({"scene":index,"state":"held",
                                         "reason":"caption_verification_failed"})
                checkpoint()
                raise
            result["scenes"].append(row)
            checkpoint()
        result["complete"]=all(r.get("transcript_verified") is True for r in result["scenes"])
        if sha256(Path(storyboard).read_bytes()).hexdigest()!=story_hash:
            raise ValueError("Storyboard changed during caption production")
        for (folder,voice),row in zip(voices,result["scenes"]):
            if row.get("transcript_verified") is True:
                if verify_captions(folder,voice,row["directory"],model)!=row:
                    raise ValueError("Caption evidence changed during batch")
        checkpoint()
        return result
    except Exception:
        logger.exception("Episode captions stopped; retain failed evidence")
        raise


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("storyboard","narration","source","model","output"):
        parser.add_argument(name)
    parser.add_argument("--opening-timed")
    parser.add_argument("--apply",action="store_true")
    a=parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    print(json.dumps(run(a.storyboard,a.narration,a.source,a.model,a.output,
                         opening_timed=a.opening_timed,apply=a.apply),indent=2))
