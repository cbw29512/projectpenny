"""Single private pinned reference edit using upstream MFlux; no native task mutation."""
import argparse
from hashlib import sha256
import json
import logging
import os
from pathlib import Path
import platform
from importlib.metadata import version
from time import monotonic

from scripts.opening_repair_contract import compile_repairs
from scripts.cinematic_shot_graph import load_plan, WIDTH, HEIGHT
from scripts.selected_shot_artwork import selected
from scripts.mlx_resident_monitor import sample, supervised, AdmissionDeferred
from scripts.mlx_reference_models import MODELS, pinned_snapshot
from scripts.mlx_repair_lineage import repair_source
from penny.qc.macbook_admission import worker_slot

logger=logging.getLogger(__name__)
VERSION="0.24.0"
CONTEXT=131072


def build_prompt(plan,shot,decision):
    if decision["next_attempt"]==2:
        return ("Edit only the first image. Keep its existing framing, character, lighting, "
                "clothing, art style and all other correct details. The second image is the "
                "unchanged identity and continuity reference, not a replacement composition. "
                "Make only these corrections: "+decision["correction"]+
                ". Preserve the rest of the first image.")
    return ("Edit the first image according to the following instructions. "
        +("The second image establishes Maya's character appearance and bedroom continuity. "
          if plan["schema"]=="penny.opening-shot-plan/v1" else
          "The second image establishes the recurring character identity; follow the new scene location and wardrobe. ")
        +
        "Preserve the graphic novel style and intended framing, except where correction is required. "
        +plan["character"]["description"]+". "+plan["continuity"]+". "
        +shot["prompt"]+". "+decision["correction"]+". "+plan["style"]+". No text or watermarks.")


def render_bound(plan_path,originals,batch,model_path,output,*,shot_id,precision="q8",prior_artwork=None,
        prior_review=None,steps=50):
    try:
        if platform.system()!="Darwin" or platform.machine()!="arm64" or version("mflux")!=VERSION:
            raise ValueError("Require the pinned Apple Silicon MFlux environment")
        # Snapshot identity is encoded in the Hugging Face cache directory.
        model,model_name,revision=pinned_snapshot(model_path,precision)
        if batch["model"]!="penny:latest":
            raise ValueError("Require existing Penny review")
        plan=load_plan(plan_path)
        row,source=repair_source(plan_path,originals,batch,shot_id,
                                 prior_artwork=prior_artwork,prior_review=prior_review)
        if type(steps) is not int or steps not in (28,50):
            raise ValueError("Only explicit 28- or 50-step trials supported")
        seed=822800+row["next_attempt"]
        shot=next(s for s in plan["shots"] if s["id"]==shot_id)
        root=Path(output).resolve()
        anchor=root/"anchor.png"
        target=root/"composition.png"
        path=root/(shot_id+"-1.png")
        prompt=build_prompt(plan,shot,row)
        import sys
        cli=Path(sys.executable).parent/"mflux-generate-flux2-edit"
        if not cli.is_file():
            raise ValueError("Pinned MFlux CLI unavailable")
        command=[str(cli),"--model",str(model),"--base-model","flux2-klein-base-4b",
                 "--image-paths",str(target),str(anchor),"--prompt",prompt,
                 "--width",str(WIDTH),"--height",str(HEIGHT),"--steps",str(steps),
                 "--guidance","1.5","--seed",str(seed),"--low-ram","--metadata","--output",str(path)]
        env={**os.environ,"HF_HUB_OFFLINE":"1","TRANSFORMERS_OFFLINE":"1",
             "HF_HUB_DISABLE_TELEMETRY":"1"}
        def prepare():
            root.mkdir(mode=0o700,exist_ok=False)
            anchor.write_bytes(selected(plan_path,originals,plan["anchor_shot"],batch["anchor_sha256"]))
            target.write_bytes(selected(plan_path,source,shot_id,row["rejected_sha256"]))
            (root/"trial.json").write_text(json.dumps({"schema":"penny.mlx-reference-trial/v1",
            "model":model_name,"revision":revision,"precision":precision,"mflux":VERSION,"decision":row,
            "anchor_sha256":batch["anchor_sha256"],"command":command,
            "steps":steps,"seed":seed,
            "native_accepted":False,"publication_authorized":False},indent=2))
        def record(value):
            with (root/"memory.jsonl").open("a") as out:
                out.write(json.dumps(value)+"\n")
            logger.info("Penny resident; memory free estimate %s%%, swap bytes %s",
                        value["free_percent"],value["swap_used_bytes"])
        start=monotonic()
        with worker_slot("penny"):
            supervised(command,env=env,log=root/"renderer.log",record=record,
                       observe=lambda:sample(batch["model_digest"],CONTEXT),prepare=prepare)
        from PIL import Image
        if path.is_symlink() or not path.is_file() or path.stat().st_size>8*1024*1024:
            raise ValueError("Missing or oversized output")
        with Image.open(path) as img:
            if img.format!="PNG" or img.size!=(WIDTH,HEIGHT):
                raise ValueError("Unexpected rendered image format")
            img.load()
        report={"schema":"penny.opening-artwork/v1","checkpoint":model_name+"@"+revision,
                "plan_sha256":batch["plan_sha256"],"width":WIDTH,"height":HEIGHT,
                "candidates":[{"shot":shot_id,"file":path.name,"seed":seed,
                    "sha256":sha256(path.read_bytes()).hexdigest()}],
                "anchor_sha256":batch["anchor_sha256"],"composition_sha256":row["rejected_sha256"],
                "direction_sha256":row["direction_sha256"],"repair_attempt":row["next_attempt"],
                "repair_review_sha256":row["review_sha256"],"creative_approved":False,
                "native_accepted":False,"publication_authorized":False,
                "elapsed_seconds":round(monotonic()-start,2),"requires_new_visual_review":True}
        (root/"report.json").write_text(json.dumps(report,indent=2))
        return report
    except AdmissionDeferred:
        logger.info("MLX trial deferred without staging or launch")
        raise
    except Exception:
        logger.exception("MLX reference trial failed; no acceptance inferred")
        raise


def run(plan_path,originals,reviews,model_path,output,**options):
    try:
        batch=compile_repairs(plan_path,originals,reviews)
        return render_bound(plan_path,originals,batch,model_path,output,**options)
    except Exception:
        logger.exception("Opening repair stopped")
        raise


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("plan","originals","reviews","model_path","output","shot"):
        parser.add_argument(name)
    parser.add_argument("--precision",choices=sorted(MODELS),default="q8")
    parser.add_argument("--prior-artwork")
    parser.add_argument("--prior-review")
    parser.add_argument("--steps",type=int,choices=(28,50),default=50)
    a=parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    print(json.dumps(run(a.plan,a.originals,a.reviews,a.model_path,a.output,shot_id=a.shot,precision=a.precision,
                         prior_artwork=a.prior_artwork,prior_review=a.prior_review,steps=a.steps),indent=2))
