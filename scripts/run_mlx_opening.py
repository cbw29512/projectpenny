"""Bounded opening-shot production/QC; no task transitions or publication."""
import argparse
import json
import logging
from pathlib import Path

from scripts.opening_repair_contract import compile_repairs
from scripts.mlx_opening_evidence import reconcile
from scripts.trial_mlx_reference_edit import run as render
from scripts.review_mlx_reference_edit import run as review
from scripts.mlx_resident_monitor import AdmissionDeferred
from penny.qc.macbook_admission import MacBookSlotBusy

logger=logging.getLogger(__name__)


def attempt(plan,originals,reviews,batch,model,shot,work,*,prior=None,bound=False):
    try:
        root=Path(work)
        root.mkdir(mode=0o700,exist_ok=True)
        art,qc=root/"result",root/"qc"
        options={} if prior is None else {"prior_artwork":Path(prior)/"result",
                                            "prior_review":Path(prior)/"qc"}
        # Never overwrite a partial or completed render. An ambiguous failed
        # attempt must be explicitly investigated, not automatically repeated.
        if qc.exists():
            return reconcile(plan,originals,batch,shot,root,prior=prior)
        if not art.exists():
            if bound:
                from scripts.trial_mlx_reference_edit import render_bound
                render_bound(plan,originals,batch,model,art,shot_id=shot,
                             precision="q6",steps=28,**options)
            else:
                render(plan,originals,reviews,model,art,shot_id=shot,
                       precision="q6",steps=28,**options)
        elif not (art/"report.json").is_file():
            raise ValueError("Partial render exists; explicit recovery required")
        if bound:
            from scripts.review_mlx_reference_edit import review_bound
            review_bound(plan,originals,batch,art,qc,fast=True,**options)
        else:
            review(plan,originals,reviews,art,qc,fast=True,**options)
        return reconcile(plan,originals,batch,shot,root,prior=prior)
    except (AdmissionDeferred,MacBookSlotBusy):
        logger.info("Opening shot deferred before next operation")
        raise
    except Exception:
        logger.exception("Opening shot stopped; preserve evidence")
        raise


def run(plan,originals,reviews,model,output,*,retained_shot,retained_first,
        retained_second,apply=False):
    try:
        batch=compile_repairs(plan,originals,reviews)
        if batch["model"]!="penny:latest":
            raise ValueError("Expected original resident Penny review")
        saved=reconcile(plan,originals,batch,retained_shot,retained_second,
                        prior=retained_first)
        if saved["action"]!="retain_candidate":
            raise ValueError("Specified retained second attempt did not pass")
        root=Path(output).resolve()
        root.mkdir(mode=0o700,exist_ok=True)
        report={"schema":"penny.private-mlx-opening/v1","plan_sha256":batch["plan_sha256"],
                "anchor_sha256":batch["anchor_sha256"],"steps":28,"precision":"q6",
                "native_accepted":False,"publication_authorized":False,
                "review_authenticated":False,"all_candidates_selected":False,"deferred":False,"shots":[]}
        def checkpoint():
            tmp=root/"report.tmp"
            tmp.write_text(json.dumps(report,indent=2))
            tmp.replace(root/"report.json")
        for original in batch["shots"]:
            shot=original["shot"]
            if original["action"]=="retain_candidate":
                report["shots"].append({"shot":shot,"decision":original,"artwork":str(Path(originals).resolve())})
            elif shot==retained_shot:
                report["shots"].append({"shot":shot,"decision":saved,
                    "artwork":str(Path(retained_second).resolve()/"result")})
            else:
                report["shots"].append({"shot":shot,"decision":None,"artwork":None,
                                        "state":"pending" if original["action"]=="refine_character" else "held"})
        checkpoint()
        if not apply:
            return report
        for item in report["shots"]:
            if item.get("state")!="pending":
                continue
            shot=item["shot"]
            first=root/shot/"attempt-1"
            first.parent.mkdir(mode=0o700,exist_ok=True)
            try:
                result=attempt(plan,originals,reviews,batch,model,shot,first)
                final=first
                if result["action"]=="refine_character":
                    final=root/shot/"attempt-2"
                    result=attempt(plan,originals,reviews,batch,model,shot,final,prior=first)
            except (AdmissionDeferred,MacBookSlotBusy) as exc:
                item.update(state="deferred",deferred_reason=type(exc).__name__)
                report["deferred"]=True
                checkpoint()
                logger.info("Opening batch deferred; resume existing output root")
                return report
            item.update(decision=result,artwork=str(final/"result"),
                        state="retained" if result["action"]=="retain_candidate" else "held")
            checkpoint()
        report["all_candidates_selected"]=all(
            x["decision"] is not None and x["decision"]["action"]=="retain_candidate"
            for x in report["shots"])
        checkpoint()
        return report
    except Exception:
        logger.exception("Private opening batch stopped; no acceptance inferred")
        raise


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("plan","originals","reviews","model","output"):
        parser.add_argument(name)
    parser.add_argument("--retained-shot",required=True)
    parser.add_argument("--retained-first",required=True)
    parser.add_argument("--retained-second",required=True)
    parser.add_argument("--apply",action="store_true")
    a=parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    print(json.dumps(run(a.plan,a.originals,a.reviews,a.model,a.output,
        retained_shot=a.retained_shot,retained_first=a.retained_first,
        retained_second=a.retained_second,apply=a.apply),indent=2))
