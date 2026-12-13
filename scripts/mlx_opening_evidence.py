"""Reconcile completed private MLX review evidence without inference."""
import logging
from pathlib import Path

from scripts.opening_edit_contract import read_json
from scripts.mlx_repair_lineage import bind_trial, repair_source
from scripts.video_review_brief import reviewer
from scripts.visual_review_contract import decide

logger=logging.getLogger(__name__)


def reconcile(plan,originals,batch,shot,work,*,prior=None):
    try:
        root=Path(work).resolve(strict=True)
        art,qc=root/"result",root/"qc"
        options={} if prior is None else {
            "prior_artwork":Path(prior)/"result","prior_review":Path(prior)/"qc"}
        source,_=repair_source(plan,originals,batch,shot,**options)
        actual,digest=bind_trial({**batch,"shots":[source]},
                                read_json(art/"report.json"),read_json(art/"trial.json"))
        review=read_json(qc/"review.json")
        if (actual!=shot or review["reviewer"]!=batch["model"]
                or review["model_digest"]!=batch["model_digest"]
                or review.get("resident_context")!=131072
                or review["review_authenticated"] is not False
                or review["publication_authorized"] is not False):
            raise ValueError("Review scope, resident model or private authority differs")
        if read_json(qc/"brief.json")!=reviewer(plan,shot,art,originals,batch["anchor_sha256"]):
            raise ValueError("Saved review inputs differ")
        decision=decide(plan,art,qc/"review.json")
        if decision!=read_json(qc/"decision.json") or decision["shot"]!=shot:
            raise ValueError("Saved decision differs")
        if decision["action"]=="retain_candidate" and decision["sha256"]!=digest:
            raise ValueError("Retained candidate differs")
        return decision
    except Exception:
        logger.exception("Completed MLX evidence refused")
        raise
