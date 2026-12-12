"""Stage the existing QC activation format from owner-reviewed private evidence.

No service changes, no token output, no inferred approval. The owner must
independently review each evidence file and supply its exact SHA-256 digest.
"""
import argparse
from hashlib import sha256
import logging
import os
from pathlib import Path
import stat
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from penny.qc.activation_gate import EVIDENCE_KEYS, SCHEMA, runtime_fingerprint
from penny.qc.activation_bundle import validate_bundle
from penny.qc.common import canonical_bytes, digest, text
from penny.qc.staged_semantic_exam import staged_config
from penny.qc.semantic_report import verify_report
from penny.qc.semantic_exam_suites import SUITES

logger=logging.getLogger(__name__)
PUBLIC_SHA="622f8af87005a91599c9cb66199c50320f30d62b6df7d576f5d56f11be52ebb4"


def approved_input(path,expected,limit):
    """Snapshot a regular owner-reviewed file, refusing symlink or digest mismatch."""
    path=Path(path)
    if not path.is_absolute() or path.resolve(strict=True)!=path:
        raise ValueError("Noncanonical approval input")
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as stream:
        info=os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink!=1
                or info.st_mode&0o077 or not 0<info.st_size<=limit):
            raise ValueError("Unsafe approval evidence")
        raw=stream.read(limit+1)
        after=os.fstat(stream.fileno())
        if (len(raw)!=info.st_size or (info.st_mtime_ns,info.st_ctime_ns)!=
                (after.st_mtime_ns,after.st_ctime_ns)
                or sha256(raw).hexdigest()!=digest(expected,"owner-approved evidence")):
            raise ValueError("Approval evidence changed")
        return raw


def stage(destination,approval_id,report,evidence,*,config_path,token_path,runtime_root):
    """Produce an exact private activation bundle; no installation."""
    try:
        destination=Path(destination)
        if (not destination.is_absolute() or destination.exists() or destination.is_symlink()
                or destination.parent.resolve(strict=True)!=destination.parent
                or set(evidence)!=set(EVIDENCE_KEYS)):
            raise ValueError("Invalid activation staging scope")
        parent=destination.parent.stat()
        if parent.st_uid!=os.getuid() or parent.st_mode&0o077:
            raise ValueError("Destination parent must be owner-private")
        text(approval_id,"owner approval reference",160)
        cfg=staged_config(config_path,token_path)
        config_raw=Path(config_path).read_bytes()
        public=approved_input(report,PUBLIC_SHA,1024*1024)
        records={name:approved_input(path,key,1024*1024)
                 for name,(path,key) in evidence.items()}
        runtime_sha=runtime_fingerprint(runtime_root)
        expected_runtime=runtime_fingerprint(Path(__file__).resolve().parents[1]/"penny/qc")
        if runtime_sha!=expected_runtime:
            raise ValueError("Installed QC runtime differs from reviewed source")
        with TemporaryDirectory(dir=destination.parent) as folder:
            bundle=Path(folder)/"bundle"
            bundle.mkdir(mode=0o700)
            (bundle/"semantic-report.jsonl").write_bytes(public)
            if verify_report(bundle/"semantic-report.jsonl",cfg,suite=SUITES[1])["report_sha256"]!=PUBLIC_SHA:
                raise ValueError("Frozen public qualification differs")
            for name,raw in records.items():
                (bundle/(name+".json")).write_bytes(raw)
            row={"schema":SCHEMA,"approval_id":approval_id,
                 "config_sha256":sha256(config_raw).hexdigest(),"runtime_sha256":runtime_sha,
                 "report_sha256":PUBLIC_SHA,
                 "evidence":{name:sha256(raw).hexdigest() for name,raw in records.items()}}
            (bundle/"activation.json").write_bytes(canonical_bytes(row))
            for path in bundle.iterdir():
                path.chmod(0o600)
            validate_bundle(bundle,config_path,token_path,runtime_root)
            if destination.exists() or destination.is_symlink():
                raise ValueError("Activation destination appeared")
            bundle.rename(destination)
        return sha256(canonical_bytes(row)).hexdigest()
    except Exception as exc:
        logger.warning("QC activation staging refused (%s)",type(exc).__name__)
        raise


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--destination",required=True,type=Path)
    parser.add_argument("--approval-id",required=True)
    parser.add_argument("--public-report",required=True,type=Path)
    for name in EVIDENCE_KEYS:
        parser.add_argument("--"+name.replace("_","-"),nargs=2,required=True,
                            metavar=("PATH","SHA256"))
    args=parser.parse_args()
    try:
        if sys.platform!="linux" or os.getuid()!=0:
            raise ValueError("Root owner-controlled NucBox maintenance only")
        os.umask(0o077)
        evidence={name:(Path(getattr(args,name)[0]),getattr(args,name)[1]) for name in EVIDENCE_KEYS}
        key=stage(args.destination,args.approval_id,args.public_report,evidence,
            config_path="/etc/penny-qc/proxy.json",token_path="/etc/penny-qc/token",
            runtime_root="/opt/penny/qc/app/penny/qc")
        print("ACTIVATION BUNDLE STAGED; NOT INSTALLED OR STARTED")
        print("Activation record SHA256:",key)
        return 0
    except Exception:
        return 1


if __name__=="__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
