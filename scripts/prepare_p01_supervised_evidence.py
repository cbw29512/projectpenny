"""Assemble owner-observed P01 evidence, without granting activation authority.

Historical facts are transcribed from the owner's target output recorded in
PR 27. The owner must review them and their exact digests before provisioning.
Current resource evidence is measured inside the existing supervised window.
"""
import argparse
from hashlib import sha256
import json
import logging
import os
from pathlib import Path
import subprocess
import sys
from time import time

from stage_qc_activation_bundle import approved_input, PUBLIC_SHA
from penny.qc.ollama_transport import local_request
from penny.qc.activation_gate import EVIDENCE_KEYS

logger = logging.getLogger(__name__)
PRIVATE_SHA = "70111fc3dfcf1f5a970658e921e0fa249760a1a9eae8ee10469e7cf6fae4d487"
MODEL_SHA = "f38aa0c53da5f8c49d08c43a99df24ff53167fe68e24664a7777288e7656fdfe"
UNITS = ("hermes-gateway.service", "colibri-qwen30b.service",
         "penny-inference.service", "hermes-incubation.service",
         "hermes-repo-improver.service")


def measured_resources():
    """Check the actual active temporary admission hold, not merely model residency."""
    runtime = Path(os.environ["XDG_RUNTIME_DIR"]).resolve(strict=True)
    window = Path(os.environ["PENNY_QC_PILOT_WINDOW"]).resolve(strict=True)
    permit = window/"research-admitted"
    if window.parent != runtime or permit.exists() or permit.is_symlink():
        raise ValueError("Supervised resource window unavailable")
    states = {}
    for unit in UNITS:
        output = subprocess.check_output(["systemctl","--user","show",unit,
                  "-p","ActiveState","-p","MainPID","-p","DropInPaths"],
                  text=True,timeout=10)
        props = dict(line.split("=",1) for line in output.splitlines() if "=" in line)
        dropin = runtime/"systemd/user"/(unit+".d")/"99-penny-p01-pilot.conf"
        if (props.get("ActiveState")!="inactive" or props.get("MainPID")!="0"
                or str(dropin) not in props.get("DropInPaths","").split()
                or dropin.read_text()!=f"[Unit]\nConditionPathExists={permit}\n"):
            raise ValueError("Competing inference unit is not held: "+unit)
        states[unit] = "inactive; temporary false start condition loaded"
    models = local_request("/api/ps",timeout=5,max_response_bytes=65536)["models"]
    if (len(models)!=1 or models[0].get("name")!="gpt-oss:20b"
            or models[0].get("digest")!=MODEL_SHA or models[0].get("context_length")!=8192
            or models[0].get("size_vram")!=models[0].get("size")
            or type(models[0].get("size_vram")) is not int or models[0]["size_vram"]<=0):
        raise ValueError("Expected sole fully GPU-resident qualified model")
    return {"schema":"penny.p01-supervised-resources/v1","sampled_at":int(time()),
            "unit_states":states,"model":"gpt-oss:20b","digest":MODEL_SHA,
            "context":8192,"vram_bytes":models[0]["size_vram"],
            "scope":"supervised QC-only window","global_gpu_lease":False,
            "direct_ollama_clients_excluded_by_owner":True}


def observed_records():
    """Historical owner output, explicitly not fresh measurement or inferred approval."""
    return {
        "held_lifecycle": {
            "schema":"penny.owner-observed-held-lifecycle/v1",
            "source":"PR 27, rollout tracker, owner physical run penny-qc-reconcile.fmz5ctBi",
            "tool_revision":"9bef0eabe2bb815dfed0607aabb15c01a9203eed",
            "observed":"HELD QC LIFECYCLE PASSED — stopped, disabled, no inspection authorized.",
            "automatic_process_recovery_observed":True,
            "scope":"historical held lifecycle; corrected adapter later installed",
            "production_authorized":False},
        "reviewer_containment": {
            "schema":"penny.owner-observed-p01-containment/v1",
            "source":"PR 27 comments 7541267042 and 7541602848; owner target logs",
            "file_probe_revision":"806c9be54f625e0d0c1fc51ada52f9688e582056",
            "workspace_controls":5,"kernel_denials":16,"file_hook_denials":32,
            "protected_roots":8,
            "signal_repair_revision":"dba390c213c4e5818bb6268a6b436a67a64c181c",
            "installed_policy_verified":True,"mach_task_port_denied":True,
            "external_signal_denied":True,"child_signal_allowed":True,
            "actual_reviewer_inspected":False,"live_dispatched_worker_verified":False,
            "whole_file_overwrite_verified":False,"production_authorized":False}}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",required=True,type=Path)
    parser.add_argument("--public-report",required=True,type=Path)
    parser.add_argument("--private-report",required=True,type=Path)
    args=parser.parse_args()
    try:
        os.umask(0o077)
        root=args.output.resolve(strict=True)
        if not root.is_dir() or root.stat().st_uid!=os.getuid() or root.stat().st_mode&0o077:
            raise ValueError("Owner-private output directory required")
        public=approved_input(args.public_report,PUBLIC_SHA,1024*1024)
        private=approved_input(args.private_report,PRIVATE_SHA,1024*1024)
        records=observed_records()
        records["target_resources"]=measured_resources()
        encoded={name:json.dumps(row,sort_keys=True,indent=2).encode()+b"\n"
                 for name,row in records.items()}
        encoded["independent_model_acceptance"]=private
        encoded["semantic-report"]=public
        for name,raw in encoded.items():
            filename=name+(".jsonl" if name=="semantic-report" else ".json")
            with (root/filename).open("xb") as stream:
                stream.write(raw)
            if name in EVIDENCE_KEYS:
                print(name,sha256(raw).hexdigest())
        print("Evidence staged for owner review; no activation authority.")
        return 0
    except Exception as exc:
        logger.error("P01 evidence assembly stopped (%s): %s",type(exc).__name__,str(exc)[:300])
        return 1


if __name__=="__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
