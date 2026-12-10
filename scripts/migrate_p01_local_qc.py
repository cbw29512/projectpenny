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

logger = logging.getLogger(__name__)
TASK = "t_15b3dc44"
REV = "dec38d93c8d34627f877c9ca843714fb0b4ab613"
OLD = {"model":"gpt-oss:20b","model_digest":"f38aa0c53da5f8c49d08c43a99df24ff53167fe68e24664a7777288e7656fdfe",
       "context":8192,"think":"high","max_prompt_bytes":16384,"max_output_tokens":4096,
       "max_response_bytes":2097152,"timeout_seconds":300,"temperature":0.2}
# Exact owner-reviewed representative text diagnostic (PR #27 comment 7572187817).
LOCAL = {"model":"penny:latest","model_digest":"f59c825126ddacf12ae0401b494080c9905982f22715cc887a40dbfb2c87ac70",
         "context":131072,"think":None,"max_prompt_bytes":16384,"max_output_tokens":2048,
         "max_response_bytes":2097152,"timeout_seconds":300,"temperature":0.0}


def candidate(raw, *, root, runtime, parse, encode):
    """Preserve all contract, evidence and deterministic principal fields."""
    try:
        row = parse(raw)
        original = runtime.validate_policy(row, TASK, root=root)
        if (original.submission.contract_id, original.submission.contract_version) != ("p01-web-source-baseline","2"):
            raise ValueError("Unexpected P01 contract")
        if (row["schema"],row["review"]["worker_id"],row["review_policy"]["model"]) == (
                "penny.native-policy/v1","qc",LOCAL) and original.remote is None:
            return raw, original
        if (row["schema"] != "penny.native-remote-policy/v1"
                or row["review"]["worker_id"] != "nucbox-qc"
                or row["review_policy"]["model"] != OLD or original.remote is None):
            raise ValueError("Existing reviewer policy differs from observed baseline")
        del row["remote"]
        row["schema"] = "penny.native-policy/v1"
        row["review"]["worker_id"] = "qc"
        row["review_policy"]["model"] = dict(LOCAL)
        desired = runtime.validate_policy(row,TASK,root=root)
        return encode(row), desired
    except Exception as exc:
        logger.error("Local reviewer candidate refused (%s)",type(exc).__name__)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo",type=Path,required=True)
    parser.add_argument("--backup",type=Path,required=True)
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument("--apply",action="store_true")
    mode.add_argument("--recover",action="store_true",
                      help="Resume exact backed-up migration after an interrupted maintenance window")
    args = parser.parse_args()
    try:
        if sys.platform != "darwin":
            raise ValueError("MacBook owner maintenance only")
        os.umask(0o077)
        home = Path.home().resolve(strict=True)
        live = home / ".hermes/hermes-agent"
        root = home / ".penny-native"
        cli = home / ".local/bin/hermes"
        if live.resolve(strict=True) != live or not cli.is_file():
            raise ValueError("Unexpected installed runtime")
        for name in package_paths(args.repo,REV):
            path = live/name
            expected = subprocess.check_output(["git","-C",str(args.repo),"show",REV+":"+name],timeout=10)
            if path.resolve(strict=True)!=path or path.read_bytes()!=expected:
                raise ValueError("Installed runtime differs: "+name)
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
        plan()
        count=len(pids())
        if count!=1 and not (args.recover and count==0):
            raise ValueError("Expected one existing gateway; explicit recovery requires exact backup")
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
            "worker_id":"qc","remote_route":False,"production_authorized":False},sort_keys=True))
        return 0
    except Exception as exc:
        logger.error("Local P01 policy migration stopped (%s); preserve recovery files",type(exc).__name__)
        return 1


if __name__=="__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
