"""Owner maintenance: change only the held P01 reviewer route and model."""
import argparse
from hashlib import sha256
import json
import logging
import os
from pathlib import Path
import subprocess
import sys
from time import sleep

from bound_install_files import write_atomic
from bound_package_inventory import package_paths
from install_bound_held import check_boards
from install_p01_policy_held import held_publication
from provision_native_production_policy import check_task, check_disjoint
from p01_local_policy_recovery import prepare_backup, verify_pair, recover_stopped
from p01_local_policy_candidate import TASK, REV, OLD, LOCAL, candidate
from p01_local_model_startup import ensure_resident, verify_installed_runtime

logger = logging.getLogger(__name__)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo",type=Path,required=True)
    parser.add_argument("--backup",type=Path,required=True)
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument("--apply",action="store_true")
    mode.add_argument("--recover",action="store_true",
                      help="Resume exact backed-up migration after an interrupted maintenance window")
    parser.add_argument("--warm-local",action="store_true",
                        help="Explicitly load only the qualified model if no model is resident")
    args = parser.parse_args()
    try:
        if sys.platform != "darwin":
            raise ValueError("MacBook owner maintenance only")
        if args.warm_local and not (args.apply or args.recover):
            raise ValueError("Model startup requires explicit held maintenance")
        os.umask(0o077)
        home = Path.home().resolve(strict=True)
        live = home / ".hermes/hermes-agent"
        root = home / ".penny-native"
        cli = home / ".local/bin/hermes"
        if live.resolve(strict=True) != live or not cli.is_file():
            raise ValueError("Unexpected installed runtime")
        verify_installed_runtime(args.repo,live,REV,package_paths=package_paths)
        sys.path.insert(0,str(live))
        from penny.qc import bound_runtime_policy as runtime
        from penny.qc.common import canonical_bytes, canonical_sha256
        from penny.qc.ollama_transport import strict_json, local_request
        from penny.qc.private_record import read_private_record, open_private_root
        from penny.qc.semantic_adapter import validate_residency
        from penny.qc.macbook_admission import worker_slot
        from hermes_cli.gateway import find_gateway_pids
        from hermes_cli.kanban_db_dispatch import _worker_alive
        if Path(runtime.__file__).resolve() != live/"penny/qc/bound_runtime_policy.py":
            raise ValueError("Unexpected installed validator")
        key = canonical_sha256({"board":"penny-business","task_id":TASK})
        def read():
            return read_private_record(root,key,max_bytes=8*1024*1024)
        raw = read()
        desired, policy = candidate(raw,root=root,runtime=runtime,parse=strict_json,encode=canonical_bytes)
        db = home/".hermes/kanban/boards/penny-business/kanban.db"
        if Path(policy.db)!=db.resolve(strict=True):
            raise ValueError("Foreign native board")
        backup = args.backup
        if not backup.is_absolute() or backup.parent.resolve(strict=True)!=backup.parent:
            raise ValueError("Noncanonical backup destination")
        check_disjoint(backup,root,home/".penny-reviewer",live,db,policy.submission.workspace,
            policy.submission.archive_root,policy.log_root,policy.receipt_root,policy.good_root)
        for directory in (root,policy.submission.archive_root,policy.log_root,policy.receipt_root,policy.good_root):
            os.close(open_private_root(directory))
        def pids():
            return set(find_gateway_pids(all_profiles=True))
        def check():
            check_boards(home/".hermes",_worker_alive)
            check_task(db,TASK,policy.submission.workspace)
        def plan():
            check()
            if read()!=raw:
                raise ValueError("Policy changed during maintenance")
            validate_residency(policy.review_policy.model,local_request("/api/ps",
                timeout=10,max_response_bytes=2097152)["models"],exclusive=True)
        def service(action):
            subprocess.run([str(cli),"-p","default","gateway",action],stdin=subprocess.DEVNULL,check=True,timeout=150)
        def wait(running):
            for _ in range(40):
                if bool(pids())==running:
                    return
                sleep(0.5)
            raise RuntimeError("Gateway did not reach requested state")
        def prepare(before):
            return candidate(before,root=root,runtime=runtime,parse=strict_json,encode=canonical_bytes)[0]
        def pair():
            return verify_pair(backup,read(),desired,prepare=prepare,open_root=open_private_root)
        def verify():
            check()
            if read()!=desired or runtime.load_policy(TASK)!=policy:
                raise RuntimeError("Local policy readback failed")
            validate_residency(policy.review_policy.model,local_request("/api/ps",
                timeout=10,max_response_bytes=2097152)["models"],exclusive=True)
        def publish():
            with worker_slot("qc"):
                if pids():
                    raise ValueError("Gateway restarted during migration")
                plan()
                pair()
                if pids() or read()!=raw:
                    raise ValueError("Maintenance boundary changed")
                if raw!=desired:
                    write_atomic(root/(key+".json"),desired,0o600)
                verify()
        count=len(pids())
        if count!=1 and not (args.recover and count==0):
            raise ValueError("Expected one existing gateway; explicit recovery requires exact backup")
        model_started=False
        if args.warm_local:
            with worker_slot("qc"):
                check()
                if read()!=raw or len(pids())!=count:
                    raise ValueError("Maintenance boundary changed")
                if args.recover:
                    pair()
                model_started=ensure_resident(policy.review_policy.model,transport=local_request,
                                              validate=validate_residency)["model_started"]
        plan()
        status="already-local" if raw==desired else "plan-valid"
        if args.recover:
            # Never manufacture predecessor bytes after an interrupted change.
            pair()
            if count==0:
                recover_stopped(check=check,publish=publish,verify=verify,pids=pids,
                                service=service,wait=wait)
                status="recovered-held"
            elif raw!=desired:
                held_publication(plan=plan,publish=publish,check=check,pids=pids,service=service,wait=wait)
                status="recovered-held"
            verify()
        elif args.apply and raw!=desired:
            # A stale/incomplete backup must fail before the healthy service stops.
            prepare_backup(backup,raw,desired,prepare=prepare,open_root=open_private_root,write=write_atomic)
            held_publication(plan=plan,publish=publish,check=check,pids=pids,service=service,wait=wait)
            verify()
            status="installed-held"
        elif raw==desired:
            verify()
        print(json.dumps({"status":status,"task_id":TASK,
            "candidate_sha256":sha256(desired).hexdigest(),"model":LOCAL["model"],
            "worker_id":"qc","remote_route":False,"model_started":model_started,
            "production_authorized":False},sort_keys=True))
        return 0
    except Exception as exc:
        logger.error("Local P01 policy migration stopped (%s); preserve recovery files",type(exc).__name__)
        return 1


if __name__=="__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
