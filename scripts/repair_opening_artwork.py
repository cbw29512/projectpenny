"""Reuse existing reviewed-shot corrections; never regenerate retained artwork."""
import argparse
import json
import logging
from pathlib import Path

from scripts.opening_repair_contract import compile_repairs
from scripts.cinematic_shot_graph import load_plan
from scripts.character_reference_graph import MODELS, workflow
from scripts.cinematic_motion_graph import preflight
from scripts.local_comfy_client import request
from scripts.repair_reviewed_shot import repair
from penny.qc.ollama_transport import local_request
from penny.qc.macbook_admission import worker_slot

logger=logging.getLogger(__name__)


def check_models(plan_path, batch, model, *, client=request):
    try:
        if model not in MODELS:
            raise ValueError("Unsupported reference-conditioned model")
        plan=load_plan(plan_path)
        targets=[r for r in batch["shots"] if r["action"]=="refine_character"]
        if not targets:
            return
        shot=next(s for s in plan["shots"] if s["id"]==targets[0]["shot"])
        graph=workflow(plan,shot,"composition.png","reference.png",model,0,"penny/preflight")
        # LoadImage choices are checked later against real staged inputs.
        preflight({k:v for k,v in graph.items() if v["class_type"]!="LoadImage"},client)
    except Exception:
        logger.exception("Character reference backend unavailable; no generation submitted")
        raise


def idle(client=request, ollama=local_request):
    try:
        queue=client("/queue")
        if queue["queue_running"] or queue["queue_pending"]:
            raise ValueError("ComfyUI is not idle")
        if ollama("/api/ps",timeout=10,max_response_bytes=262144)["models"]:
            raise ValueError("Vision model still resident; require exclusive image generation window")
    except Exception:
        logger.exception("Image generation admission refused; no model eviction")
        raise


def run(plan, originals, reviews, model, comfy, output, *, apply=False):
    try:
        batch=compile_repairs(plan,originals,reviews)
        root=Path(output).resolve()
        root.mkdir(mode=0o700,exist_ok=False)
        (root/"plan.json").write_text(json.dumps(batch,indent=2))
        rows=batch["shots"]
        targets=[r for r in rows if r["action"]=="refine_character"]
        result={"schema":"penny.private-opening-repair/v1","anchor_sha256":batch["anchor_sha256"],
                "retained":[r["shot"] for r in rows if r["action"]=="retain_candidate"],
                "planned":[r["shot"] for r in targets],
                "held":[r["shot"] for r in rows if r["action"]=="hold"],"generated":[],
                "model":model,"backend_ready":False,"native_accepted":False,
                "publication_authorized":False}
        report=root/"report.json"
        def checkpoint():
            tmp=root/"report.tmp"
            tmp.write_text(json.dumps(result,indent=2))
            tmp.replace(report)
        checkpoint()
        if not targets:
            return result
        check_models(plan,batch,model)
        result["backend_ready"]=True
        checkpoint()
        if not apply:
            return result
        # Same OS admission lock as native MacBook workers. Owner must also
        # exclude direct/manual clients; no new scheduler or daemon.
        with worker_slot("penny"):
            for row in targets:
                idle()
                if compile_repairs(plan,originals,reviews)!=batch:
                    raise ValueError("Original reviewed evidence changed")
                shot=row["shot"]
                output_dir=root/shot
                generated=repair(plan,originals,originals,Path(reviews)/shot/"review.json",
                    batch["anchor_sha256"],model,comfy,output_dir)
                if (generated["decision"]!=row
                        or len(generated["report"]["candidates"])!=2):
                    raise ValueError("Incomplete repair generation")
                result["generated"].append({"shot":shot,"candidates":generated["report"]["candidates"],
                                            "requires_new_visual_review":True})
                checkpoint()
                logger.info("Generated correction candidates for %s",shot)
        return result
    except Exception:
        logger.exception("Opening repair stopped; preserve existing evidence and candidates")
        raise


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("plan","originals","reviews","model","comfy","output"):
        parser.add_argument(name)
    parser.add_argument("--apply",action="store_true",
                        help="Owner-controlled exclusive generation window only")
    a=parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    print(json.dumps(run(a.plan,a.originals,a.reviews,a.model,a.comfy,a.output,
                         apply=a.apply),indent=2))
