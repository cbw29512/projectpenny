"""Generate one candidate at a time using existing SDXL, then reuse fast QC."""
from hashlib import sha256
from io import BytesIO
import json
import logging
from pathlib import Path
from uuid import uuid4

from penny.qc.macbook_admission import worker_slot
from scripts.cinematic_shot_graph import load_plan,workflow,WIDTH,HEIGHT
from scripts.local_comfy_client import request,render
from scripts.inspect_visual_shot import inspect
from scripts.opening_edit_contract import read_json
from scripts.selected_shot_artwork import selected
from scripts.continuation_artwork_contract import bound_review
from scripts.run_mlx_opening import attempt
from scripts.mlx_opening_evidence import reconcile

logger=logging.getLogger(__name__)


def original(plan,shot,checkpoint,root,seed,correction=""):
    try:
        root=Path(root)
        key=shot+"-1"
        plan_hash=sha256(Path(plan).read_bytes()).hexdigest()
        if root.exists():
            report=read_json(root/"report.json")
            if (report["checkpoint"]!=checkpoint or report["seed"]!=seed
                    or report["correction"]!=correction or len(report["candidates"])!=1):
                raise ValueError("Cached original candidate differs")
            selected(plan,root,shot,report["candidates"][0]["sha256"])
            return
        data=load_plan(plan)
        spec=next(s for s in data["shots"] if s["id"]==shot)
        if correction:
            spec={**spec,"prompt":spec["prompt"]+". Correction: "+correction}
        graph=workflow(data,spec,checkpoint,seed,f"penny/{uuid4().hex}/{key}")
        with worker_slot("penny"):
            queue=request("/queue")
            if queue["queue_running"] or queue["queue_pending"]:
                raise ValueError("ComfyUI already has work")
            choices=request("/object_info/CheckpointLoaderSimple")["CheckpointLoaderSimple"]["input"]["required"]["ckpt_name"][0]
            if checkpoint not in choices:
                raise ValueError("Existing SDXL checkpoint missing")
            root.mkdir(mode=0o700)
            (root/"workflow.json").write_text(json.dumps(graph,indent=2))
            prompt,raw=render(graph)
            from PIL import Image
            with Image.open(BytesIO(raw)) as img:
                if img.format!="PNG" or img.size!=(WIDTH,HEIGHT):
                    raise ValueError("Unexpected image size")
                img.load()
            (root/(key+".png")).write_bytes(raw)
            report={"schema":"penny.opening-artwork/v1","checkpoint":checkpoint,
                    "plan_sha256":plan_hash,"width":WIDTH,"height":HEIGHT,
                    "seed":seed,"correction":correction,
                    "candidates":[{"shot":shot,"file":key+".png","seed":seed,
                                   "prompt_id":prompt,"sha256":sha256(raw).hexdigest()}],
                    "creative_approved":False,"native_accepted":False,"publication_authorized":False}
            (root/"report.json").write_text(json.dumps(report,indent=2))
    except Exception:
        logger.exception("Continuation SDXL stopped; preserve submitted evidence")
        raise


def shot_art(plan,shot,anchor_root,anchor_batch,checkpoint,model,root,seed):
    try:
        root=Path(root)
        root.mkdir(mode=0o700,exist_ok=True)
        digest,anchor=anchor_batch["model_digest"],anchor_batch["anchor_sha256"]
        correction=""
        for index in range(2):
            work=root/f"original-{index+1}"
            work.mkdir(mode=0o700,exist_ok=True)
            art,qc=work/"result",work/"qc"
            original(plan,shot,checkpoint,art,seed+index,correction)
            if not qc.exists():
                with worker_slot("qc"):
                    inspect(plan,shot,art,anchor_root,anchor,digest,qc,model="penny:latest",
                            resident_context=131072,fast=True)
            decision=bound_review(plan,shot,art,anchor_root,qc,anchor,digest)
            if decision["action"]=="retain_candidate":
                return art,decision
            if decision["action"]=="refine_character":
                # Build a report containing the exact rejected composition and
                # immutable anchor. MLX uses the existing plan/report contract.
                original_root=work/"bound-originals"
                anchor_report=read_json(anchor_root/"report.json")
                source_report=read_json(art/"report.json")
                report={**source_report,"candidates":anchor_report["candidates"]+source_report["candidates"]}
                if not original_root.exists():
                    original_root.mkdir(mode=0o700)
                    for directory,entry in ((anchor_root,anchor_report["candidates"][0]),
                                            (art,source_report["candidates"][0])):
                        (original_root/entry["file"]).write_bytes((directory/entry["file"]).read_bytes())
                    (original_root/"report.json").write_text(json.dumps(report,indent=2))
                if read_json(original_root/"report.json")!=report:
                    raise ValueError("Bound original report differs")
                selected(plan,original_root,shot,decision["rejected_sha256"])
                selected(plan,original_root,anchor_report["candidates"][0]["shot"],anchor)
                batch={**anchor_batch,"plan_sha256":source_report["plan_sha256"],"shots":[decision]}
                first=work/"attempt-1"
                result=attempt(plan,original_root,None,batch,model,shot,first,bound=True)
                final=first
                if result["action"]=="refine_character":
                    final=work/"attempt-2"
                    result=attempt(plan,original_root,None,batch,model,shot,final,prior=first,bound=True)
                if result["action"]=="retain_candidate":
                    return final/"result",result
                return final/"result",result
            if decision.get("reason")!="original_regeneration_required":
                return art,decision
            # Non-reference shots may be regenerated once using actual QC feedback.
            correction=read_json(qc/"review.json")["candidates"][0]["correction"]
            if not correction:
                return art,decision
        return art,decision
    except Exception:
        logger.exception("Continuation shot stopped")
        raise
