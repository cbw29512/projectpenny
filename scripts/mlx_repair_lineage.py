"""Verify explicit first and second MLX repair lineage without new inference."""
import logging
from pathlib import Path

from scripts.opening_edit_contract import read_json
from scripts.mlx_reference_models import MODELS
from scripts.selected_shot_artwork import selected
from scripts.video_review_brief import reviewer
from scripts.visual_review_contract import decide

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



def repair_source(plan,originals,batch,shot_id,*,prior_artwork=None,prior_review=None):
    """Reuse first correction only after its exact QC evidence is reconciled.

    Second attempts are explicitly scoped. No unverified recursive chains.
    """
    try:
        if (prior_artwork is None)!=(prior_review is None):
            raise ValueError("Both prior artwork and review are required")
        original=next(r for r in batch["shots"] if r["shot"]==shot_id)
        if original["action"]!="refine_character" or original["next_attempt"]!=1:
            raise ValueError("Expected original rejected shot")
        if prior_artwork is None:
            return original,Path(originals)
        root=Path(prior_artwork).resolve(strict=True)
        qc=Path(prior_review).resolve(strict=True)
        shot,digest=bind_trial(batch,read_json(root/"report.json"),read_json(root/"trial.json"))
        if shot!=shot_id:
            raise ValueError("Prior trial belongs to a different shot")
        review=read_json(qc/"review.json")
        if (review["reviewer"]!=batch["model"]
                or review["model_digest"]!=batch["model_digest"]
                or review.get("resident_context")!=131072
                or review["review_authenticated"] is not False
                or review["publication_authorized"] is not False):
            raise ValueError("Prior review model or authority differs")
        if read_json(qc/"brief.json")!=reviewer(plan,shot,root,originals,batch["anchor_sha256"]):
            raise ValueError("Prior review inputs differ")
        row=decide(plan,root,qc/"review.json")
        if (row!=read_json(qc/"decision.json") or row["action"]!="refine_character"
                or row["shot"]!=shot_id or row["attempt"]!=1
                or row["next_attempt"]!=2 or row["rejected_sha256"]!=digest):
            raise ValueError("No verified second repair decision")
        selected(plan,root,shot,digest)
        return row,root
    except Exception:
        logger.exception("MLX repair lineage refused")
        raise
