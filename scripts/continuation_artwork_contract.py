"""Project continuation: verify and reuse the original master character."""
from hashlib import sha256
import json
import logging
from pathlib import Path

from scripts.cinematic_shot_graph import load_plan,WIDTH,HEIGHT
from scripts.opening_repair_contract import compile_repairs
from scripts.opening_edit_contract import read_json
from scripts.selected_shot_artwork import selected
from scripts.video_review_brief import reviewer
from scripts.visual_review_contract import decide

logger=logging.getLogger(__name__)


def anchor_source(plan,originals,reviews):
    try:
        batch=compile_repairs(plan,originals,reviews)
        old=load_plan(plan)
        row=next(r for r in batch["shots"] if r["shot"]==old["anchor_shot"])
        if row["action"]!="retain_candidate" or batch["model"]!="penny:latest":
            raise ValueError("Retained master character required")
        raw=selected(plan,originals,row["shot"],row["sha256"])
        return old,batch,raw
    except Exception:
        logger.exception("Continuation anchor refused")
        raise


def bound_review(plan,shot,art,originals,qc,anchor,digest):
    try:
        root=Path(qc)
        review=read_json(root/"review.json")
        if (review["reviewer"]!="penny:latest" or review["model_digest"]!=digest
                or review["resident_context"]!=131072
                or review["review_authenticated"] is not False
                or review["publication_authorized"] is not False):
            raise ValueError("Review identity differs")
        if read_json(root/"brief.json")!=reviewer(plan,shot,art,originals,anchor):
            raise ValueError("Review brief differs")
        row=decide(plan,art,root/"review.json")
        if row!=read_json(root/"decision.json") or row["shot"]!=shot:
            raise ValueError("Review decision differs")
        return row
    except Exception:
        logger.exception("Continuation review refused")
        raise


def stage_anchor(plan,root,old,batch,raw):
    try:
        root=Path(root)
        shot=old["anchor_shot"]
        name=shot+"-1.png"
        report={"schema":"penny.opening-artwork/v1","checkpoint":"retained-opening-reference",
                "plan_sha256":sha256(Path(plan).read_bytes()).hexdigest(),
                "width":WIDTH,"height":HEIGHT,
                "candidates":[{"shot":shot,"file":name,"sha256":batch["anchor_sha256"]}],
                "source_plan_sha256":batch["plan_sha256"],
                "source_review_report_sha256":batch["review_report_sha256"],
                "creative_approved":False,"native_accepted":False,"publication_authorized":False}
        if root.exists():
            if read_json(root/"report.json")!=report or selected(plan,root,shot,batch["anchor_sha256"])!=raw:
                raise ValueError("Cached reference differs")
        else:
            root.mkdir(mode=0o700)
            (root/name).write_bytes(raw)
            (root/"report.json").write_text(json.dumps(report,indent=2))
        return root
    except Exception:
        logger.exception("Reference staging refused")
        raise
