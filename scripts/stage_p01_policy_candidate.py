#!/usr/bin/env python3
"""Stage the fixed P01 candidate; inputs must be owner-approved and private."""
import argparse
from hashlib import sha256
import logging
import os
from pathlib import Path
import stat
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from penny.qc.common import canonical_bytes, canonical_sha256, exact_object, ValidationLimits
from penny.qc.ollama_transport import strict_json
from penny.qc.private_record import open_private_root, persist_private_record
from penny.qc.p01_policy_candidate import prepare_candidate
from penny.qc.p01_edition import LIVE_P01_TASK
from penny.qc.p01_web_contract import PATHS
from penny.qc.p01_web_baseline import SOURCE
from penny.qc.bound_remote_review import parse_remote
from penny.qc.reviewer_credentials import reviewer_key
from penny.qc.workspace_capture import snapshot_workspace
from provision_native_production_policy import check_task, check_disjoint

logger = logging.getLogger(__name__)


def private_input(path, cap):
    path = Path(path)
    if path.resolve(strict=True)!=path or not path.is_absolute():
        raise ValueError("Noncanonical private deployment input")
    os.close(open_private_root(path.parent))
    fd = os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as stream:
        info = os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid()
                or info.st_nlink!=1 or info.st_mode&0o077 or not 0<info.st_size<=cap):
            raise ValueError("Unsafe private deployment input")
        raw = stream.read(cap+1)
        after = os.fstat(stream.fileno())
        if len(raw)!=info.st_size or (info.st_mtime_ns,info.st_ctime_ns)!=(after.st_mtime_ns,after.st_ctime_ns):
            raise ValueError("Deployment input changed")
        return raw


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("stage","deployment","reviewer","comparison"):
        parser.add_argument("--"+name,type=Path,required=True)
    args=parser.parse_args()
    try:
        if sys.platform!="darwin":
            raise ValueError("MacBook owner staging only")
        os.umask(0o077)
        home=Path.home().resolve(strict=True)
        root=home/".penny-native"
        reviewer_root=home/".penny-reviewer"
        stage=args.stage
        os.close(open_private_root(stage))
        deployment=strict_json(private_input(args.deployment,16384))
        remote=strict_json(private_input(args.reviewer,16384))
        exact_object(deployment,("db","workspace","archive_root","log_root","receipt_root",
                     "good_root","limits","model","principal","correction_limit"),"deployment")
        db=home/".hermes/kanban/boards/penny-business/kanban.db"
        workspace=home/"Penny/products/web-bible-learning"
        if deployment["db"]!=str(db) or deployment["workspace"]!=str(workspace):
            raise ValueError("P01 deployment does not bind the actual card")
        check_task(db,LIVE_P01_TASK,str(workspace))
        protected=(root,reviewer_root,workspace,db,*(deployment[n] for n in
                   ("archive_root","log_root","receipt_root","good_root")))
        check_disjoint(stage,*protected)
        for path in (args.deployment,args.reviewer,args.comparison):
            check_disjoint(path,*protected)
        parse_remote(remote,workspace=str(workspace))
        credential=canonical_bytes({"schema":"penny.remote-reviewer/v1",
                                    "task_id":LIVE_P01_TASK,"remote":remote})
        artifacts=snapshot_workspace(str(workspace),PATHS,limits=ValidationLimits(**deployment["limits"]))
        raw=prepare_candidate(deployment=deployment,artifacts=artifacts,
            source=artifacts[SOURCE],comparison=private_input(args.comparison,1024*1024),
            credential_sha256=sha256(credential).hexdigest(),policy_root=root)
        key=canonical_sha256({"board":"penny-business","task_id":LIVE_P01_TASK})
        persist_private_record(stage,reviewer_key(LIVE_P01_TASK),credential)
        persist_private_record(stage,key,raw)
        print("CANDIDATE STAGED; NO POLICY INSTALLED; NO CARD RELEASED")
        print("Owner review digest:",sha256(raw).hexdigest())
        return 0
    except Exception as exc:
        logger.error("P01 candidate staging stopped (%s)",type(exc).__name__)
        return 1


if __name__=="__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
