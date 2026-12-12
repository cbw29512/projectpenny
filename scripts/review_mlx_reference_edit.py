"""Review an exact completed MLX repair using the existing resident vision model."""
import argparse
import json
import logging
from pathlib import Path

from penny.qc.macbook_admission import worker_slot
from scripts.opening_repair_contract import compile_repairs
from scripts.opening_edit_contract import read_json
from scripts.mlx_reference_models import MODELS
from scripts.inspect_visual_shot import inspect
from scripts.selected_shot_artwork import selected

logger=logging.getLogger(__name__)


def bind_trial(batch, report, trial):
    """Validate repair provenance before any inference or new decision."""
    try:
        if trial["schema"]!="penny.mlx-reference-trial/v1":
            raise ValueError("Unexpected MLX trial schema")
        name,revision=MODELS[trial["precision"]]
        row=trial["decision"]
        if (row not in batch["shots"] or row["action"]!="refine_character"
                or trial["model"]!=name or trial["revision"]!=revision
                or trial["anchor_sha256"]!=batch["anchor_sha256"]
                or trial["native_accepted"] is not False
                or trial["publication_authorized"] is not False):
            raise ValueError("Trial is not bound to original repair decision")
        expected={"schema":"penny.opening-artwork/v1","checkpoint":name+"@"+revision,
                  "plan_sha256":batch["plan_sha256"],"anchor_sha256":batch["anchor_sha256"],
                  "composition_sha256":row["rejected_sha256"],
                  "direction_sha256":row["direction_sha256"],
                  "repair_attempt":row["next_attempt"],
                  "repair_review_sha256":row["review_sha256"],
                  "creative_approved":False,"native_accepted":False,
                  "publication_authorized":False,"requires_new_visual_review":True}
        if any(report.get(k)!=v for k,v in expected.items()):
            raise ValueError("Completed render provenance differs")
        candidates=report["candidates"]
        if len(candidates)!=1 or candidates[0]["shot"]!=row["shot"]:
            raise ValueError("Expected one completed trial candidate")
        return row["shot"],candidates[0]["sha256"]
    except Exception:
        logger.exception("MLX review evidence refused")
        raise


def run(plan,originals,reviews,artwork,output,*,fast=False):
    try:
        root=Path(artwork).resolve(strict=True)
        batch=compile_repairs(plan,originals,reviews)
        if batch["model"]!="penny:latest":
            raise ValueError("Expected resident Penny reviewer")
        shot,digest=bind_trial(batch,read_json(root/"report.json"),
                               read_json(root/"trial.json"))
        selected(plan,root,shot,digest)
        with worker_slot("qc"):
            return inspect(plan,shot,root,originals,batch["anchor_sha256"],
                           batch["model_digest"],output,model=batch["model"],
                           resident_context=131072,fast=fast)
    except Exception:
        logger.exception("MLX repair review stopped; no approval inferred")
        raise


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("plan","originals","reviews","artwork","output"):
        parser.add_argument(name)
    parser.add_argument("--fast",action="store_true",help="Experimental resident Penny budget")
    a=parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    print(json.dumps(run(a.plan,a.originals,a.reviews,a.artwork,a.output,fast=a.fast),indent=2))
