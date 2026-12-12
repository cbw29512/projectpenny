"""Freeze private opening selections from original and MLX review chains."""
import logging
from pathlib import Path

from scripts.opening_repair_contract import compile_repairs
from scripts.opening_edit_contract import read_json
from scripts.mlx_opening_evidence import reconcile
from scripts.selected_shot_artwork import selected
from scripts.cinematic_shot_graph import WIDTH,HEIGHT

logger=logging.getLogger(__name__)


def retained(plan,originals,reviews,batch_root,*,retained_shot,retained_first,retained_second):
    """Re-derive every retained decision. The batch report is not authority."""
    try:
        batch=compile_repairs(plan,originals,reviews)
        root=Path(batch_root).resolve(strict=True)
        report=read_json(root/"report.json")
        if (report["schema"]!="penny.private-mlx-opening/v1"
                or report["plan_sha256"]!=batch["plan_sha256"]
                or report["anchor_sha256"]!=batch["anchor_sha256"]
                or report["all_candidates_selected"] is not True
                or report["deferred"] is not False
                or any(report[k] is not False for k in
                       ("native_accepted","review_authenticated","publication_authorized"))
                or [r["shot"] for r in report["shots"]]!=[r["shot"] for r in batch["shots"]]):
            raise ValueError("Opening has incomplete or inconsistent private selection")
        result=[]
        for original,row in zip(batch["shots"],report["shots"]):
            shot=original["shot"]
            decision=row["decision"]
            if original["action"]=="retain_candidate":
                actual=original
                art=Path(originals).resolve(strict=True)
            else:
                if shot==retained_shot:
                    work=Path(retained_second).resolve(strict=True)
                    prior=Path(retained_first).resolve(strict=True)
                    if decision["attempt"]!=2:
                        raise ValueError("Retained phone must be second repair")
                else:
                    attempt=decision["attempt"]
                    if type(attempt) is not int or attempt not in (1,2):
                        raise ValueError("Unsupported repair lineage")
                    work=root/shot/f"attempt-{attempt}"
                    prior=root/shot/"attempt-1" if attempt==2 else None
                actual=reconcile(plan,originals,batch,shot,work,prior=prior)
                art=work/"result"
            if (decision!=actual or actual["action"]!="retain_candidate"
                    or Path(row["artwork"]).resolve(strict=True)!=art.resolve(strict=True)):
                raise ValueError("Selection differs from exact reviewed candidate")
            source=read_json(art/"report.json")
            if (source["width"],source["height"])!=(WIDTH,HEIGHT):
                raise ValueError("Unexpected opening image size")
            raw=selected(plan,art,shot,actual["sha256"])
            result.append((shot,raw,actual))
        return result
    except Exception:
        logger.exception("Retained opening evidence refused")
        raise
