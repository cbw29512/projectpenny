"""Resumable private episode narration using existing local Storyteller tools."""
from contextlib import nullcontext
from hashlib import sha256
from importlib.metadata import version
import json
import logging
import os
from pathlib import Path
import subprocess
import sys

from penny.qc.macbook_admission import worker_slot,MacBookSlotBusy
from scripts.animated_story_contract import story
from scripts.audition_neural_voice import PACKAGE,RATE
from scripts.qualify_storyteller import command,verify_reference,REFERENCE_TEXT
from scripts.episode_voice_mastering import finish
from scripts.mlx_resident_monitor import supervised,sample,AdmissionDeferred,MemoryBudgetExceeded
from scripts.episode_voice_recovery import trial_sample,archive_memory_failure
from scripts.voice_idle_resources import reclaim
from scripts.voice_exclusive_phase import voice_phase,exclusive_sample
from scripts.episode_narration_contract import pinned_model,identity,verify_scene

logger=logging.getLogger(__name__)
FF="/opt/homebrew/bin/ffmpeg"

def produce(root,expected,narration,reference,reference_text,model,digest,*,qualification=None,exclusive=None):
    try:
        if root.exists() and ((root/"report.json").is_file() or qualification is None):
            return verify_scene(root,expected,narration)
        reuse=provenance=resources=None
        if qualification is not None and expected["scene"] in (2,3):
            reuse,provenance=trial_sample(qualification,expected["scene"],narration,reference_text)
        def prepare():
            root.mkdir(mode=0o700,exist_ok=False)
            (root/"generated").mkdir()
            (root/"narration.txt").write_text(narration,encoding="utf-8")
            if resources is not None:
                (root/"admission.json").write_text(json.dumps(resources,indent=2))
        with (worker_slot("penny") if exclusive is None else nullcontext()):
            if root.exists():
                if reuse is None:
                    raise ValueError("Partial scene requires explicit recovery")
                archive_memory_failure(root,narration)
            if reuse is not None:
                prepare()
                (root/"raw.wav").write_bytes(reuse)
            elif expected["scene"]==1 and narration==reference_text:
                prepare()
                (root/"raw.wav").write_bytes(reference.read_bytes())
            else:
                cmd=command(model,reference,reference_text,narration,root/"generated")
                env={**os.environ,"HF_HUB_OFFLINE":"1","TRANSFORMERS_OFFLINE":"1",
                     "HF_HUB_DISABLE_TELEMETRY":"1"}
                def record(row):
                    with (root/"memory.jsonl").open("a") as stream:
                        stream.write(json.dumps(row)+"\n")
                if root.with_name(root.name+".memory-aborted-2").exists():
                    raise ValueError("Bounded voice retry exhausted")
                resources=reclaim(digest) if exclusive is None else exclusive
                observe=sample if exclusive is None else exclusive_sample
                try:
                    supervised(cmd,env=env,log=root/"voice.log",record=record,
                               observe=lambda:observe(digest,131072),prepare=prepare,settle_after_exit=True)
                except MemoryBudgetExceeded:
                    attempt=archive_memory_failure(root,narration)
                    if attempt==1:
                        raise AdmissionDeferred("Voice memory violation; resume once after recovery")
                    raise
                wavs=sorted((root/"generated").glob("*.wav"))
                if len(wavs)!=1 or wavs[0].is_symlink():
                    raise ValueError("Expected one local scene voice")
                subprocess.run([FF,"-nostdin","-v","error","-n","-i",str(wavs[0]),
                                "-ac","1","-ar",str(RATE),"-c:a","pcm_s16le",
                                str(root/"raw.wav")],check=True,timeout=30)
            return finish(root,expected,narration,provenance,resources)
    except (AdmissionDeferred,MacBookSlotBusy):
        logger.info("Narration deferred before next scene")
        raise
    except Exception:
        logger.exception("Narration stopped; preserve partial scene evidence")
        raise

def _run(storyboard,reference,transcript,model,output,digest,*,apply=False,qualification=None,exclusive=None):
    try:
        data=story(storyboard)
        story_hash=sha256(Path(storyboard).read_bytes()).hexdigest()
        reference,transcript=Path(reference),Path(transcript)
        original=REFERENCE_TEXT
        if qualification is not None and data["scenes"][0]["narration"]!=original:
            raise ValueError("Pilot voice trials cannot be reused for a different opening")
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
                if folder.exists() and (folder/"report.json").is_file():
                    row=verify_scene(folder,expected,text)
                elif apply:
                    row=produce(folder,expected,text,reference,original,model,digest,qualification=qualification,exclusive=exclusive)
                elif folder.exists():
                    raise ValueError("Partial scene requires apply and exact recovery evidence")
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

def run(storyboard,reference,transcript,model,output,digest,*,sequential=False,**options):
    try:
        args=(storyboard,reference,transcript,model,output,digest)
        if sequential and options.get("apply"):
            with voice_phase(output,digest) as resources:
                return _run(*args,exclusive=resources,**options)
        return _run(*args,**options)
    except Exception:
        logger.exception("Episode narration orchestration stopped")
        raise

if __name__=="__main__":
    from scripts.episode_narration_cli import main
    main()
