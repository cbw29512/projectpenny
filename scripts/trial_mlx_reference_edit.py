"""Single private Q8 reference edit using upstream MFlux; no native task mutation."""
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
from scripts.mlx_resident_monitor import sample, supervised
from penny.qc.macbook_admission import worker_slot

logger=logging.getLogger(__name__)
VERSION="0.24.0"
MODEL="mflux-community/flux-2-klein-base-4b-mflux-q8"
REVISION="eba2ef41e5ac332b91f845f297086b23925e683d"
CONTEXT=131072


def build_prompt(plan,shot,decision):
    return ("Edit the first image according to the following instructions. "
        "The second image establishes Maya's character appearance and bedroom continuity. "
        "Preserve the graphic novel style and intended framing, except where correction is required. "
        +plan["character"]["description"]+". "+plan["continuity"]+". "
        +shot["prompt"]+". "+decision["correction"]+". "+plan["style"]+". No text or watermarks.")


def run(plan_path,originals,reviews,model_path,output,*,shot_id):
    try:
        if platform.system()!="Darwin" or platform.machine()!="arm64" or version("mflux")!=VERSION:
            raise ValueError("Require the pinned Apple Silicon MFlux environment")
        # Snapshot identity is encoded in the Hugging Face cache directory.
        model=Path(model_path).resolve(strict=True)
        if model.name!=REVISION or model.parent.name!="snapshots" or model.parent.parent.name!="models--"+MODEL.replace("/","--"):
            raise ValueError("Require the exact downloaded Q8 snapshot")
        batch=compile_repairs(plan_path,originals,reviews)
        if batch["model"]!="penny:latest":
            raise ValueError("Require existing Penny review")
        plan=load_plan(plan_path)
        row=next(r for r in batch["shots"] if r["shot"]==shot_id)
        if row["action"]!="refine_character":
            raise ValueError("Only repair a rejected original shot")
        shot=next(s for s in plan["shots"] if s["id"]==shot_id)
        root=Path(output).resolve()
        root.mkdir(mode=0o700,exist_ok=False)
        anchor=root/"anchor.png"
        target=root/"composition.png"
        anchor.write_bytes(selected(plan_path,originals,plan["anchor_shot"],batch["anchor_sha256"]))
        target.write_bytes(selected(plan_path,originals,shot_id,row["rejected_sha256"]))
        path=root/(shot_id+"-1.png")
        prompt=build_prompt(plan,shot,row)
        import sys
        cli=Path(sys.executable).parent/"mflux-generate-flux2-edit"
        if not cli.is_file():
            raise ValueError("Pinned MFlux CLI unavailable")
        command=[str(cli),"--model",str(model),"--base-model","flux2-klein-base-4b",
                 "--image-paths",str(target),str(anchor),"--prompt",prompt,
                 "--width",str(WIDTH),"--height",str(HEIGHT),"--steps","50",
                 "--guidance","1.5","--seed","822801","--low-ram","--metadata","--output",str(path)]
        env={**os.environ,"HF_HUB_OFFLINE":"1","TRANSFORMERS_OFFLINE":"1",
             "HF_HUB_DISABLE_TELEMETRY":"1"}
        (root/"trial.json").write_text(json.dumps({"schema":"penny.mlx-reference-trial/v1",
            "model":MODEL,"revision":REVISION,"mflux":VERSION,"decision":row,
            "anchor_sha256":batch["anchor_sha256"],"command":command,
            "native_accepted":False,"publication_authorized":False},indent=2))
        def record(value):
            with (root/"memory.jsonl").open("a") as out:
                out.write(json.dumps(value)+"\n")
            logger.info("Penny resident; memory free estimate %s%%, swap bytes %s",
                        value["free_percent"],value["swap_used_bytes"])
        start=monotonic()
        with worker_slot("penny"):
            supervised(command,env=env,log=root/"renderer.log",record=record,
                       observe=lambda:sample(batch["model_digest"],CONTEXT))
        from PIL import Image
        if path.is_symlink() or not path.is_file() or path.stat().st_size>8*1024*1024:
            raise ValueError("Missing or oversized output")
        with Image.open(path) as img:
            if img.format!="PNG" or img.size!=(WIDTH,HEIGHT):
                raise ValueError("Unexpected rendered image format")
            img.load()
        report={"schema":"penny.opening-artwork/v1","checkpoint":MODEL+"@"+REVISION,
                "plan_sha256":batch["plan_sha256"],"width":WIDTH,"height":HEIGHT,
                "candidates":[{"shot":shot_id,"file":path.name,"seed":822801,
                    "sha256":sha256(path.read_bytes()).hexdigest()}],
                "anchor_sha256":batch["anchor_sha256"],"composition_sha256":row["rejected_sha256"],
                "direction_sha256":row["direction_sha256"],"repair_attempt":row["next_attempt"],
                "repair_review_sha256":row["review_sha256"],"creative_approved":False,
                "native_accepted":False,"publication_authorized":False,
                "elapsed_seconds":round(monotonic()-start,2),"requires_new_visual_review":True}
        (root/"report.json").write_text(json.dumps(report,indent=2))
        return report
    except Exception:
        logger.exception("MLX reference trial failed; no acceptance inferred")
        raise


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("plan","originals","reviews","model_path","output","shot"):
        parser.add_argument(name)
    a=parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    print(json.dumps(run(a.plan,a.originals,a.reviews,a.model_path,a.output,shot_id=a.shot),indent=2))
