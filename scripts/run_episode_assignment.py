"""Private episode assignment executor for a trusted Hermes integration.

Not a scheduler, native claim, approval or release. A gateway adapter must
authenticate its existing claim before invoking this candidate.
"""
import argparse
from hashlib import sha256
import json
import logging
from pathlib import Path
import subprocess
import os
import fcntl
from contextlib import contextmanager

from scripts.episode_assignment_inputs import load,canonical_dir
from scripts.episode_assignment_stages import stages
from scripts.remux_timed_subtitles import checked_bytes,require_digest
from scripts.prepared_asset_staging import staged_directory

logger=logging.getLogger(__name__)
CODE=Path(__file__).resolve().parents[1]


@contextmanager
def execution_lock(root):
    """One cooperative execution of a task output; no new task queue."""
    try:
        fd=os.open(root/".execution.lock",os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
        try:
            fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
            yield
        finally:
            os.close(fd)
    except Exception:
        logger.exception("Assignment execution lock refused")
        raise


def snapshot(job,root):
    try:
        target=root/"inputs"
        if not target.exists():
            with staged_directory(target) as stage:
                for path,name,key in ((job.storyboard,"storyboard.json","story_sha256"),
                                      (job.directions,"direction.json","direction_sha256")):
                    raw=checked_bytes(path,65536)
                    require_digest(raw,job.identity[key])
                    (stage/name).write_bytes(raw)
                (stage/"assignment.json").write_text(json.dumps(job.identity,sort_keys=True))
        if json.loads(checked_bytes(target/"assignment.json",65536))!=job.identity:
            raise ValueError("Existing output belongs to a different assignment revision")
        for name,key in (("storyboard.json","story_sha256"),("direction.json","direction_sha256")):
            require_digest(checked_bytes(target/name,65536),job.identity[key])
    except Exception:
        logger.exception("Assignment snapshot refused")
        raise


def gate(path,key,identity):
    try:
        row=json.loads(checked_bytes(path,262144))
        if (row.get("native_accepted") is not False or row.get("publication_authorized") is not False
                or ("story_sha256" in row and row["story_sha256"]!=identity["story_sha256"])):
            raise ValueError("Private stage evidence differs")
        if row.get("deferred") is True:
            return "deferred"
        if row.get(key) is not True or row.get("held"):
            return "held"
        return "complete"
    except Exception:
        logger.exception("Episode stage gate refused")
        raise


def execute(task_id,workspace,profile,profile_digest,output_parent,*,apply=False):
    try:
        job=load(task_id,workspace,profile,profile_digest)
        parent=canonical_dir(output_parent)
        if parent.is_relative_to(job.workspace) or job.workspace.is_relative_to(parent):
            raise ValueError("Private runtime output must be separate from producer workspace")
        root=parent/task_id
        result={**job.identity,"stages":[],"state":"planned","complete":False}
        if not apply:
            result["stages"]=[{"stage":name,"state":"pending"} for name,_,_,_ in stages(job,root)]
            return result
        if root.is_symlink():
            raise ValueError("Unsafe task output")
        root.mkdir(mode=0o700,exist_ok=True)
        with execution_lock(root):
            snapshot(job,root)
            def save():
                tmp=root/"assignment-status.tmp"
                tmp.write_text(json.dumps(result,indent=2))
                tmp.replace(root/"assignment-status.json")
            result["state"]="running"
            save()
            for name,report,key,command in stages(job,root):
                try:
                    if name=="narration" and report.is_file() and not (report.parent/"penny-restore-required.json").exists() and gate(report,key,job.identity)=="complete":
                        command=[arg for arg in command if arg not in ("--sequential","--apply")]
                    if name!="assembly" or not report.exists():
                        # A native adapter must supply its own lease/timeout
                        # supervision for these long-running private stages.
                        subprocess.run([str(arg) for arg in command],cwd=CODE,check=True,timeout=72*3600)
                    state=gate(report,key,job.identity)
                except Exception as exc:
                    logger.exception("Assignment stage stopped: %s",name)
                    result["stages"].append({"stage":name,"state":"held","error":type(exc).__name__})
                    result["state"]="held"
                    save()
                    raise
                result["stages"].append({"stage":name,"state":state})
                if state!="complete":
                    result["state"]=state
                    save()
                    return result
                save()
            snapshot(job,root)
            # A changing live workspace cannot be silently treated as this revision.
            if load(task_id,workspace,profile,profile_digest).identity!=job.identity:
                raise ValueError("Assignment changed during execution")
            result.update(state="private_candidate_ready",complete=True)
            save()
            return result
    except Exception:
        logger.exception("Private episode assignment stopped")
        raise


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("task_id","workspace","profile","profile_digest","output_parent"):
        parser.add_argument(name)
    parser.add_argument("--apply",action="store_true")
    args=parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    result=execute(**vars(args))
    print(json.dumps(result,indent=2))
    raise SystemExit(0 if result["state"] in ("planned","private_candidate_ready") else 75)
