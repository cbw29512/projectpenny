"""Import only an owner-authenticated product export into a separate NAS copy.

The receipt is an identity, not independent remote proof: the caller must
obtain this bundle directly over the pinned owner SSH route. No credentials.
"""
import argparse
import base64
import fcntl
from hashlib import sha256
import json
import logging
import os
from pathlib import Path
import re
import shutil
import stat
import sys
from tempfile import mkdtemp

logger=logging.getLogger(__name__)
MAX_BUNDLE=32*1024*1024
MANIFEST="QC-ACCEPTANCE.json"


def validate(row,task_id):
    try:
        if (type(row) is not dict or set(row)!={"schema","task_id","request_sha256",
                "receipt_sha256","review_run_id","revision","files"}
                or row["schema"]!="penny.owner-good-export/v1" or row["task_id"]!=task_id
                or not re.fullmatch(r"t_[a-f0-9]{8}",task_id)
                or type(row["review_run_id"]) is not int or row["review_run_id"]<=0):
            raise ValueError("Invalid export identity")
        for key in ("request_sha256","receipt_sha256","revision"):
            if type(row[key]) is not str or not re.fullmatch(r"[a-f0-9]{64}",row[key]):
                raise ValueError("Invalid export digest")
        files=row["files"]
        if type(files) is not list or not 1<=len(files)<=200:
            raise ValueError("Invalid artifact count")
        artifacts={}
        folded={MANIFEST.casefold()}
        spellings={MANIFEST.casefold():MANIFEST}
        total=0
        for item in files:
            if type(item) is not dict or set(item)!={"path","sha256","size_bytes","base64"}:
                raise ValueError("Invalid artifact record")
            path=item["path"]
            if type(path) is not str or len(path)>240 or path.casefold()==MANIFEST.casefold():
                raise ValueError("Unsafe artifact path")
            parts=path.split("/")
            if any(not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_. -]{0,99}",p)
                   or p.endswith(("."," ")) or p.split(".")[0].upper() in
                   {"CON","PRN","AUX","NUL",*[f"COM{i}" for i in range(1,10)],
                    *[f"LPT{i}" for i in range(1,10)]} for p in parts):
                raise ValueError("Artifact name is not portable")
            if path.casefold() in folded:
                raise ValueError("Conflicting artifact paths")
            folded.add(path.casefold())
            # Check every prefix, not only complete file paths: NAS clients
            # may resolve differently cased directory names as one directory.
            for i in range(1,len(parts)+1):
                prefix="/".join(parts[:i])
                if spellings.setdefault(prefix.casefold(),prefix)!=prefix:
                    raise ValueError("Conflicting artifact path spelling")
            size=item["size_bytes"]
            if type(size) is not int or not 0<=size<=MAX_BUNDLE:
                raise ValueError("Invalid artifact byte count")
            total+=size
            if total>MAX_BUNDLE or type(item["base64"]) is not str or len(item["base64"])!=4*((size+2)//3):
                raise ValueError("Export size exceeds bounds")
            raw=base64.b64decode(item["base64"],validate=True)
            if len(raw)!=size or sha256(raw).hexdigest()!=item["sha256"]:
                raise ValueError("Artifact hash differs")
            artifacts[path]=raw
        for path in folded:
            if any(str(p) in folded for p in Path(path).parents if str(p)!="."):
                raise ValueError("File/directory name collision")
        manifest={k:v for k,v in row.items() if k!="files"}
        manifest["files"]=[{k:v for k,v in f.items() if k!="base64"} for f in files]
        artifacts[MANIFEST]=(json.dumps(manifest,sort_keys=True,indent=2)+"\n").encode()
        return artifacts
    except Exception:
        logger.exception("Product export validation failed")
        raise


def receive(root,row,task_id):
    stage=None
    try:
        artifacts=validate(row,task_id)
        if not root.is_absolute() or root.resolve(strict=True)!=root or not root.is_dir():
            raise ValueError("Canonical existing NAS destination required")
        target=root/(task_id+"-"+row["request_sha256"])
        # Serialize owner imports without replacing an accepted revision.
        with (root/".good-export.lock").open("a") as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            if os.path.lexists(target):
                if target.is_symlink() or not target.is_dir():
                    raise ValueError("Unsafe existing export")
                existing={}
                for path in target.rglob("*"):
                    if path.is_symlink() or not (path.is_file() or path.is_dir()):
                        raise ValueError("Unsafe existing artifact")
                    if path.is_file():
                        name=str(path.relative_to(target))
                        if name not in artifacts or path.stat().st_size!=len(artifacts[name]):
                            raise ValueError("Existing product inventory differs")
                        existing[name]=path.read_bytes()
                if existing!=artifacts:
                    raise ValueError("Existing product bytes differ; no overwrite")
                return target
            stage=Path(mkdtemp(prefix=".pending-good-",dir=root))
            for name,raw in artifacts.items():
                dest=stage/name
                dest.parent.mkdir(mode=0o750,parents=True,exist_ok=True)
                with dest.open("xb") as stream:
                    stream.write(raw)
                    stream.flush()
                    os.fsync(stream.fileno())
                dest.chmod(0o440)
            for directory in sorted((p for p in stage.rglob("*") if p.is_dir()),
                                    key=lambda p:len(p.parts),reverse=True):
                directory.chmod(0o550)
            stage.chmod(0o550)
            if os.path.lexists(target):
                raise ValueError("Destination appeared; no overwrite")
            os.rename(stage,target)
            stage=None
            return target
    except Exception:
        logger.exception("NAS Good import stopped")
        raise
    finally:
        if stage is not None:
            stage.chmod(0o700)
            for p in stage.rglob("*"):
                if p.is_dir():
                    p.chmod(0o700)
            shutil.rmtree(stage)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,required=True)
    p.add_argument("--task-id",required=True)
    args=p.parse_args()
    try:
        raw=sys.stdin.buffer.read(MAX_BUNDLE+1)
        if len(raw)>MAX_BUNDLE:
            raise ValueError("Transfer exceeds size limit")
        print(receive(args.root,json.loads(raw),args.task_id))
        return 0
    except Exception:
        return 1


if __name__=="__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
