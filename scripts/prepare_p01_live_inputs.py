"""Prepare exact P01 policy inputs from the installed QC config and actual workspace.

Owner maintenance only. Input is private JSON over the existing SSH session.
Never releases a card, starts a model, changes the gateway or prints a token.
"""
from dataclasses import asdict
import json
import logging
import os
from pathlib import Path
import subprocess
import sys
from tempfile import mkdtemp

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from penny.qc.adapter_config import AdapterConfig
from penny.qc.common import ValidationLimits, canonical_bytes, exact_object
from penny.qc.p01_web_contract import PATHS, CHECKS, CRITERIA
from penny.qc.p01_policy_candidate import SOURCE_SHA, COMPARISON_SHA
from penny.qc.private_record import open_private_root
from penny.qc.bound_remote_review import parse_remote
from provision_native_production_policy import check_task
from hashlib import sha256

logger=logging.getLogger(__name__)
TASK="t_15b3dc44"


def private_dir(path):
    path.mkdir(mode=0o700,exist_ok=True)
    os.close(open_private_root(path))
    return path


def prepare(home, inputs):
    exact_object(inputs,("adapter","token"),"installed reviewer inputs")
    cfg=AdapterConfig(**inputs["adapter"])
    if (cfg.model,cfg.context,cfg.think,cfg.temperature)!=("gpt-oss:20b",8192,"high",0.2):
        raise ValueError("Unexpected qualified model")
    if cfg.model_digest!="f38aa0c53da5f8c49d08c43a99df24ff53167fe68e24664a7777288e7656fdfe":
        raise ValueError("Unexpected qualified model digest")
    workspace=home/"Penny/products/web-bible-learning"
    db=home/".hermes/kanban/boards/penny-business/kanban.db"
    comparison=home/"Penny/p01-reference.Qnu52q/comparison.json"
    check_task(db,TASK,str(workspace))
    if sha256(comparison.read_bytes()).hexdigest()!=COMPARISON_SHA:
        raise ValueError("Exact independent source comparison unavailable")
    remote={"host":"192.168.50.50","key":str(home/".ssh/penny_nucbox_qc_ed25519"),
            "known":str(home/".ssh/penny_nucbox_qc_known_hosts"),
            "token":inputs["token"],"max_health_age":90}
    parse_remote(remote,workspace=str(workspace))
    # Scope exactly the six actual files. Reserve bounded space for corrections;
    # these are proposed operational caps, not fabricated measured results.
    sizes=[(workspace/name).stat().st_size for name in PATHS]
    if max(sizes)>256*1024 or sum(sizes)>1024*1024:
        raise ValueError("Actual package exceeds proposed bounded MVP envelope")
    limits=ValidationLimits(2*1024*1024,len(PATHS),256*1024,1024*1024,
        len(CRITERIA),len(CHECKS),64,32,1,4000,240)
    # No overlap with producer workspace, native policy or reviewer credential.
    storage=private_dir(home/".penny-p01-data")
    roots={name:str(private_dir(storage/name)) for name in
           ("archive_root","log_root","receipt_root","good_root")}
    stage=Path(mkdtemp(prefix="penny-p01-live-policy.",dir=home))
    private_dir(stage)
    deployment={"db":str(db),"workspace":str(workspace),**roots,
        "limits":asdict(limits),"model":asdict(cfg),"principal":"nucbox-qc",
        "correction_limit":2}
    for name,value in (("deployment.json",deployment),("reviewer.json",remote)):
        with (stage/name).open("xb") as stream:
            stream.write(canonical_bytes(value))
    command=[sys.executable,"-B",str(Path(__file__).with_name("stage_p01_policy_candidate.py")),
        "--stage",str(stage),"--deployment",str(stage/"deployment.json"),
        "--reviewer",str(stage/"reviewer.json"),"--comparison",str(comparison)]
    try:
        subprocess.run(command,check=True,timeout=60)
    finally:
        # The staged digest-bound reviewer record is the only needed copy.
        (stage/"reviewer.json").unlink(missing_ok=True)
    print("P01 stage:",stage)
    print("Measured package:",sum(sizes),"bytes;",len(sizes),"files")
    print("Proposed correction limit: 2; review queue limit: 1")
    return stage


def main():
    try:
        if sys.platform!="darwin":
            raise ValueError("MacBook owner maintenance only")
        os.umask(0o077)
        inputs=json.loads(sys.stdin.buffer.read(16385))
        prepare(Path.home().resolve(strict=True),inputs)
        return 0
    except Exception as exc:
        logger.error("P01 staging stopped (%s)",type(exc).__name__)
        return 1


if __name__=="__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
