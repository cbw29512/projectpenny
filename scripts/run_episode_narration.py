"""Resumable private episode narration using existing local Storyteller tools."""
import argparse
from hashlib import sha256
from importlib.metadata import version
import json
import logging
import os
from pathlib import Path
import subprocess
import sys
import textwrap

from penny.qc.macbook_admission import worker_slot,MacBookSlotBusy
from scripts.animated_story_contract import story
from scripts.audition_neural_voice import measure,PACKAGE,RATE
from scripts.qualify_storyteller import command,verify_reference
from scripts.master_opening_voice import master_recording
from scripts.mlx_resident_monitor import supervised,sample,AdmissionDeferred
from scripts.episode_narration_contract import pinned_model,identity,verify_scene

logger=logging.getLogger(__name__)
FF="/opt/homebrew/bin/ffmpeg"


def produce(root,expected,narration,reference,reference_text,model,digest):
    try:
        if root.exists():
            return verify_scene(root,expected,narration)
        def prepare():
            root.mkdir(mode=0o700,exist_ok=False)
            (root/"generated").mkdir()
            (root/"narration.txt").write_text(narration,encoding="utf-8")
        with worker_slot("penny"):
            if expected["scene"]==1:
                prepare()
                (root/"raw.wav").write_bytes(reference.read_bytes())
            else:
                cmd=command(model,reference,reference_text,narration,root/"generated")
                env={**os.environ,"HF_HUB_OFFLINE":"1","TRANSFORMERS_OFFLINE":"1",
                     "HF_HUB_DISABLE_TELEMETRY":"1"}
                def record(row):
                    with (root/"memory.jsonl").open("a") as stream:
                        stream.write(json.dumps(row)+"\n")
                supervised(cmd,env=env,log=root/"voice.log",record=record,
                           observe=lambda:sample(digest,131072),prepare=prepare)
                wavs=sorted((root/"generated").glob("*.wav"))
                if len(wavs)!=1 or wavs[0].is_symlink():
                    raise ValueError("Expected one local scene voice")
                subprocess.run([FF,"-nostdin","-v","error","-n","-i",str(wavs[0]),
                                "-ac","1","-ar",str(RATE),"-c:a","pcm_s16le",
                                str(root/"raw.wav")],check=True,timeout=30)
            raw=measure(root/"raw.wav")
            (root/"speech").mkdir()
            target=root/"speech/narration.wav"
            mastered=master_recording(root/"raw.wav",target)
            lines=textwrap.wrap(" ".join(narration.split()),width=78,
                                break_long_words=False,break_on_hyphens=False)
            if not lines or any(len(line)>84 for line in lines):
                raise ValueError("Unsupported narration caption width")
            (root/"script.json").write_text(json.dumps(lines),encoding="utf-8")
            row={**expected,"raw":raw,"mastered":mastered,
                 "mastered_sha256":sha256(target.read_bytes()).hexdigest(),
                 "transcript_verified":False,"perceptual_approved":False}
            (root/"report.json").write_text(json.dumps(row,indent=2))
            return verify_scene(root,expected,narration)
    except (AdmissionDeferred,MacBookSlotBusy):
        logger.info("Narration deferred before next scene")
        raise
    except Exception:
        logger.exception("Narration stopped; preserve partial scene evidence")
        raise


def run(storyboard,reference,transcript,model,output,digest,*,apply=False):
    try:
        data=story(storyboard)
        story_hash=sha256(Path(storyboard).read_bytes()).hexdigest()
        reference,transcript=Path(reference),Path(transcript)
        original=data["scenes"][0]["narration"]
        verify_reference(reference,transcript,original)
        model=pinned_model(model)
        if apply and (sys.platform!="darwin" or os.uname().machine!="arm64"
                      or version("mlx-audio")!=PACKAGE):
            raise ValueError("Pinned Apple Silicon voice environment required")
        import re
        if not re.fullmatch(r"[0-9a-f]{64}",digest):
            raise ValueError("Exact resident Penny digest required")
        root=Path(output).resolve()
        root.mkdir(mode=0o700,exist_ok=True)
        report={"schema":"penny.private-episode-narration/v1","story_sha256":story_hash,
                "scene_count":len(data["scenes"]),"scenes":[],"complete":False,
                "deferred":False,"native_accepted":False,"publication_authorized":False}
        def checkpoint():
            temp=root/"report.tmp"
            temp.write_text(json.dumps(report,indent=2))
            temp.replace(root/"report.json")
        for index,scene in enumerate(data["scenes"],1):
            text=scene["narration"]
            expected=identity(story_hash,index,text)
            folder=root/f"scene-{index:02d}"
            try:
                if folder.exists():
                    row=verify_scene(folder,expected,text)
                elif apply:
                    row=produce(folder,expected,text,reference,original,model,digest)
                else:
                    row={**expected,"state":"pending"}
            except (AdmissionDeferred,MacBookSlotBusy):
                report["deferred"]=True
                checkpoint()
                return report
            report["scenes"].append(row)
            checkpoint()
        report["complete"]=all("mastered_sha256" in row for row in report["scenes"])
        verify_reference(reference,transcript,original)
        if sha256(Path(storyboard).read_bytes()).hexdigest()!=story_hash:
            raise ValueError("Storyboard changed during narration")
        checkpoint()
        return report
    except Exception:
        logger.exception("Private episode narration stopped")
        raise


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("storyboard","reference","transcript","model","output","digest"):
        parser.add_argument(name)
    parser.add_argument("--apply",action="store_true")
    a=parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    print(json.dumps(run(a.storyboard,a.reference,a.transcript,a.model,a.output,a.digest,
                         apply=a.apply),indent=2))
