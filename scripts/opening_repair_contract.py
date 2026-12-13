"""Reconcile a complete physical opening review into a bounded repair plan."""
from hashlib import sha256
import logging
from pathlib import Path

from scripts.cinematic_shot_graph import load_plan
from scripts.opening_edit_contract import read_json
from scripts.video_review_brief import reviewer
from scripts.visual_review_contract import decide

logger=logging.getLogger(__name__)


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def compile_repairs(plan_path, artwork, review_root):
    try:
        plan=load_plan(plan_path)
        artwork=Path(artwork).resolve(strict=True)
        root=Path(review_root).resolve(strict=True)
        report=read_json(root/"report.json")
        anchor=plan["anchor_shot"]
        shots=[s["id"] for s in plan["shots"] if s["scene"]==1]
        ordered=[anchor]+[s for s in shots if s!=anchor]
        if (anchor not in shots or report["schema"]!="penny.private-opening-review/v1"
                or report["plan_sha256"]!=digest(plan_path)
                or report["complete"] is not True or report["unreviewed"]!=[]
                or report["review_authenticated"] is not False
                or report["native_accepted"] is not False
                or report["publication_authorized"] is not False
                or [r["shot"] for r in report["reviewed"]]!=ordered):
            raise ValueError("Expected a complete private review of the original opening")
        anchor_sha=None
        rows=[]
        for row in report["reviewed"]:
            shot=row["shot"]
            review=root/shot/"review.json"
            observed=read_json(review)
            if (observed["reviewer"]!=report["model"]
                    or observed["model_digest"]!=report["model_digest"]
                    or observed.get("resident_context")!=report.get("resident_context")
                    or observed["review_authenticated"] is not False):
                raise ValueError("Review model or private authority differs")
            brief=reviewer(plan_path,shot,artwork,artwork,anchor_sha)
            if read_json(root/shot/"brief.json")!=brief:
                raise ValueError("Review reference or actual candidate inputs changed")
            decision=decide(plan_path,artwork,review)
            if (decision!=row["decision"] or decision!=read_json(root/shot/"decision.json")
                    or digest(review)!=row["review_sha256"] or decision["shot"]!=shot
                    or decision["action"]!=row["action"] or decision["attempt"]!=0):
                raise ValueError("Original review decision differs")
            if shot==anchor:
                if decision["action"]!="retain_candidate":
                    raise ValueError("No retained character reference")
                anchor_sha=decision["sha256"]
                if anchor_sha!=report["anchor_sha256"]:
                    raise ValueError("Opening reference differs from retained image")
            rows.append(decision)
        return {"schema":"penny.private-opening-repair-plan/v1",
                "plan_sha256":digest(plan_path),"review_report_sha256":digest(root/"report.json"),
                "anchor_sha256":anchor_sha,"model":report["model"],
                "model_digest":report["model_digest"],"shots":rows,
                "all_candidates_selected":all(r["action"]=="retain_candidate" for r in rows),
                "review_authenticated":False,"native_accepted":False,
                "publication_authorized":False}
    except Exception:
        logger.exception("Opening repair evidence refused")
        raise
