"""Private original opening QC using the existing vision and review contracts."""
import argparse
from hashlib import sha256
import json
import logging
from pathlib import Path

from scripts.cinematic_shot_graph import load_plan
from scripts.inspect_visual_shot import inspect
from scripts.local_visual_observer import CANDIDATE_MODELS, model_preflight
from scripts.opening_edit_contract import read_json

logger=logging.getLogger(__name__)


def run(plan_path, artwork, model, digest, output, *, inspector=inspect, preflight=model_preflight, resident_context=None):
    try:
        plan=load_plan(plan_path)
        shots=[s["id"] for s in plan["shots"] if s["scene"]==1]
        anchor=plan["anchor_shot"]
        if anchor not in shots:
            raise ValueError("Opening must contain character anchor")
        options={"model":model}
        if resident_context is not None:
            options["resident_context"]=resident_context
        preflight(digest,**options)
        root=Path(output)
        root.mkdir(mode=0o700,exist_ok=False)
        # Review anchor before any cross-shot comparison. Do not silently use
        # a failed reference or claim local observations are native acceptance.
        rows=[]
        anchor_sha=None
        for shot in [anchor]+[s for s in shots if s!=anchor]:
            if shot!=anchor and anchor_sha is None:
                break
            result=inspector(plan_path,shot,artwork,artwork,anchor_sha,digest,
                             root/shot,**options)
            review_file=root/shot/"review.json"
            rows.append({"shot":shot,"action":result["action"],
                         "decision":result,"review_sha256":sha256(review_file.read_bytes()).hexdigest()})
            if shot==anchor and result["action"]=="retain_candidate":
                anchor_sha=result["sha256"]
            logger.info("Reviewed %s: %s",shot,result["action"])
        complete=len(rows)==len(shots)
        report={"schema":"penny.private-opening-review/v1",
                "model":model,"model_digest":digest,"resident_context":resident_context,
                "anchor_sha256":anchor_sha,
                "plan_sha256":sha256(Path(plan_path).read_bytes()).hexdigest(),
                "reviewed":rows,"unreviewed":[s for s in shots if s not in {r["shot"] for r in rows}],
                "complete":complete,"all_candidates_selected":complete and all(
                    r["action"]=="retain_candidate" for r in rows),
                "review_authenticated":False,"native_accepted":False,
                "publication_authorized":False}
        (root/"report.json").write_text(json.dumps(report,indent=2))
        return report
    except Exception:
        logger.exception("Opening QC stopped; preserve completed shot evidence")
        raise


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("plan","artwork","model_digest","output"):
        parser.add_argument(name)
    parser.add_argument("--model",required=True,choices=sorted(CANDIDATE_MODELS))
    parser.add_argument("--reuse-resident-context",type=int)
    a=parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    print(json.dumps(run(a.plan,a.artwork,a.model,a.model_digest,a.output,
                         resident_context=a.reuse_resident_context),indent=2))
