"""Review an exact completed MLX repair using the existing resident vision model."""
import argparse
import json
import logging
from pathlib import Path

from penny.qc.macbook_admission import worker_slot
from scripts.opening_repair_contract import compile_repairs
from scripts.opening_edit_contract import read_json
from scripts.mlx_repair_lineage import bind_trial, repair_source
from scripts.inspect_visual_shot import inspect
from scripts.selected_shot_artwork import selected

logger=logging.getLogger(__name__)



def review_bound(plan,originals,batch,artwork,output,*,fast=False,prior_artwork=None,prior_review=None):
    try:
        root=Path(artwork).resolve(strict=True)
        if batch["model"]!="penny:latest":
            raise ValueError("Expected resident Penny reviewer")
        trial=read_json(root/"trial.json")
        row,_=repair_source(plan,originals,batch,trial["decision"]["shot"],
                            prior_artwork=prior_artwork,prior_review=prior_review)
        shot,digest=bind_trial({**batch,"shots":[row]},read_json(root/"report.json"),trial)
        selected(plan,root,shot,digest)
        with worker_slot("qc"):
            return inspect(plan,shot,root,originals,batch["anchor_sha256"],
                           batch["model_digest"],output,model=batch["model"],
                           resident_context=131072,fast=fast)
    except Exception:
        logger.exception("MLX repair review stopped; no approval inferred")
        raise


def run(plan,originals,reviews,artwork,output,**options):
    try:
        return review_bound(plan,originals,compile_repairs(plan,originals,reviews),artwork,output,**options)
    except Exception:
        logger.exception("Opening review stopped")
        raise


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("plan","originals","reviews","artwork","output"):
        parser.add_argument(name)
    parser.add_argument("--fast",action="store_true",help="Experimental resident Penny budget")
    parser.add_argument("--prior-artwork")
    parser.add_argument("--prior-review")
    a=parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    print(json.dumps(run(a.plan,a.originals,a.reviews,a.artwork,a.output,fast=a.fast,
                         prior_artwork=a.prior_artwork,prior_review=a.prior_review),indent=2))
