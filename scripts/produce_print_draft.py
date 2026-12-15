"""One owner-side print production command; reuse the existing stage contracts."""
import argparse
import json
import logging
import os
from pathlib import Path
from time import monotonic

from scripts.local_visual_observer import model_preflight
from scripts.print_choice_contract import MODEL
from scripts.print_story_contract import load_job
from scripts.print_learning import scope, collect
from scripts.repair_print_draft import repair
from scripts.review_print_draft import review
from scripts.run_print_draft import prepare, finish, require_idle

logger = logging.getLogger(__name__)


def record(path, row):
    with path.open("x", encoding="utf-8") as target:
        json.dump(row, target, indent=2, allow_nan=False)


def preflight(model_digest, binary_dir):
    """Fail before GPU work if the chosen existing publishing tools are missing."""
    try:
        import PIL
        import reportlab
        if binary_dir is not None:
            tools = Path(binary_dir)
            if not tools.is_absolute() or any(
                    not (tools / name).is_file() or not os.access(tools / name, os.X_OK)
                    for name in ("pdfinfo", "pdfimages", "pdftotext", "pdftoppm")):
                raise ValueError("Explicit PDF inspection tools unavailable")
        require_idle()
        model_preflight(model_digest, model=MODEL)
        return {"pillow": PIL.__version__, "reportlab": reportlab.Version}
    except Exception:
        logger.exception("Print production prerequisites not satisfied")
        raise


def produce(jobs, kind, checkpoint, output, *, model_digest, binary_dir=None, learn_from=(), expected_history=None):
    """Generate, choose, correct once if necessary, and export a candidate PDF."""
    try:
        root = Path(output)
        job, job_hash = load_job(jobs, kind)
        versions = preflight(model_digest, binary_dir)
        learning_scope = scope(job, kind, checkpoint, model_digest, versions)
        history = collect(learn_from, learning_scope, job_hash)
        if expected_history is not None and history != expected_history:
            raise ValueError("Historical context changed after planning")
        root.mkdir(mode=0o700, exist_ok=False)
        record(root / "assignment.json", {
            "schema": "penny.print-production/v1", "job_sha256": job_hash,
            "kind": kind, "project_id": job.get("project"), "checkpoint": checkpoint, "model": MODEL,
            "model_digest": model_digest, "tools": versions,
            "page_count": len(job["layout"]["pages"]), "learning_scope": learning_scope,
            "historical_outcomes": history,
            "owner_approved": False, "publication_authorized": False})
        started = monotonic()
        artwork, observation = root / "artwork-1", root / "review-1"
        original = prepare(jobs, kind, checkpoint, artwork)
        first = review(jobs, kind, artwork, observation, model_digest=model_digest, history=history)
        if first["report_sha256"] != original["report_sha256"]:
            raise ValueError("First review belongs to another artwork set")
        repaired = 0
        if first["repair_assets"] and not first["blocked_assets"]:
            revised, second_review = root / "artwork-2", root / "review-2"
            updated = repair(jobs, kind, artwork, revised, first["repair_assets"],
                             source_sha256=first["report_sha256"], review_dir=observation,
                             model_digest=model_digest)
            repaired = updated["rendered_alternates"]
            final = review(jobs, kind, revised, second_review,
                           model_digest=model_digest, prior_review=observation, history=history)
            if final["report_sha256"] != updated["report_sha256"]:
                raise ValueError("Repair review belongs to another artwork set")
            artwork, observation = revised, second_review
        else:
            final = first
        result = {"schema": "penny.print-production-result/v1",
                  "job_sha256": job_hash, "report_sha256": final["report_sha256"],
                  "artwork": artwork.name, "review": observation.name,
                  "initial_candidates": len(original["candidates"]),
                  "alternate_renders": repaired, "repair_assets": final["repair_assets"],
                  "blocked_assets": final["blocked_assets"],
                  "owner_approved": False, "publication_authorized": False,
                  "print_ready": False, "state": "blocked"}
        if final["choices_file"] == "choices.json" and not final["repair_assets"] and not final["blocked_assets"]:
            delivery = finish(jobs, kind, artwork, observation / "choices.json",
                              root / "draft", binary_dir=binary_dir)
            result.update(state="awaiting_owner", pdf="draft/" + delivery["pdf"],
                          pdf_sha256=delivery["pdf_sha256"],
                          pages=delivery["pages"],
                          resolution_gate_pass=delivery["resolution_gate_pass"],
                          independent_inspection=delivery["independent_inspection"],
                          geometry_and_render_pass=delivery["geometry_and_render_pass"])
        # Capture learning inputs in the existing result, not another archive.
        # A valid export records technical progress, never creative acceptance.
        result["learning"] = {
            "kind": kind, "model": MODEL, "model_digest": model_digest,
            "checkpoint": checkpoint, "tools": versions,
            "initial_rejected_assets": first["repair_assets"],
            "initial_uncertain_assets": first["blocked_assets"],
            "first_pass_selected_assets": first.get("reviewed_assets") - len(first["repair_assets"]) - len(first["blocked_assets"])
                if type(first.get("reviewed_assets")) is int else None,
            "repeat_review_calls_avoided": final.get("reused_assets"),
            "technical_outcome": result["state"],
            "owner_quality_outcome": "unknown", "prior_outcomes_used": len(history),
        }
        result["elapsed_seconds"] = round(monotonic() - started, 2)
        record(root / "result.json", result)
        return result
    except Exception:
        logger.exception("Print production stopped; preserve existing stages for reconciliation")
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("jobs", "kind", "checkpoint", "output"):
        parser.add_argument(name)
    parser.add_argument("--model-digest", required=True)
    parser.add_argument("--binary-dir")
    parser.add_argument("--learn-from", action="append", default=[])
    try:
        os.umask(0o077)
        result = produce(**vars(parser.parse_args()))
        print(json.dumps(result, indent=2))
        return 0 if result["state"] == "awaiting_owner" else 1
    except Exception:
        logger.exception("Print production command failed")
        return 2


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
