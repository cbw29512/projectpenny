"""Two explicit print-draft stages using existing render, selection and PDF tools."""
import argparse
import json
import logging
import os
from pathlib import Path
import subprocess

from penny.qc.macbook_admission import worker_slot
from penny.qc.ollama_transport import local_request
from scripts.generate_print_artwork import generate
from scripts.verify_print_candidates import verify
from scripts.select_print_draft import select
from scripts.export_story_interior import export
from scripts.inspect_story_interior import inspect
from scripts.print_story_contract import read_record, load_job
from scripts.mlx_resident_monitor import memory_sample

logger = logging.getLogger(__name__)


def require_idle():
    """Fail closed rather than evict models, restart services or overlap exams."""
    try:
        lock = Path.home() / "Penny/audits/.expanded-model-exam.lock"
        processes = subprocess.check_output(["ps", "-axo", "command"], text=True, timeout=10)
        if lock.exists() or any(name in processes for name in
                ("penny.qc.exam_runner", "scripts.run_creative_plan_exam")):
            raise RuntimeError("Model examination active")
        if local_request("/api/ps", timeout=5, max_response_bytes=1024**2)["models"]:
            raise RuntimeError("Ollama model resident; defer rendering")
        if memory_sample()["free_percent"] < 25:
            raise RuntimeError("Insufficient initial memory headroom")
    except Exception:
        logger.exception("Print render admission refused")
        raise


def prepare(jobs, kind, checkpoint, artwork, *, variants=1):
    """Reuse exact completed candidates; never resubmit a partial render."""
    try:
        load_job(jobs, kind)
        if type(variants) is not int or variants not in (1, 2):
            raise ValueError("Require one or two candidates")
        root = Path(artwork)
        if root.is_symlink():
            raise ValueError("Symlinked artwork directory refused")
        if root.exists():
            report, _ = read_record(root / "report.json")
            if report.get("checkpoint") != checkpoint:
                raise ValueError("Existing candidate checkpoint differs")
            if report.get("variants_per_asset", 2) != variants:
                raise ValueError("Existing candidate count differs; use explicit prior count")
            result = verify(jobs, kind, root)
            return {**result, "reused": True}
        with worker_slot("penny"):
            require_idle()
            generate(jobs, kind, checkpoint, root, variants=variants)
            result = verify(jobs, kind, root)
        return {**result, "reused": False}
    except Exception:
        logger.exception("Print preparation stopped; preserve evidence")
        raise


def finish(jobs, kind, artwork, choices, output, *, binary_dir=None):
    """Export a new draft revision from explicit choices without any inference."""
    try:
        root = Path(output)
        # Validate before staging; select() re-verifies exact image bytes.
        verify(jobs, kind, artwork)
        root.mkdir(mode=0o700, exist_ok=False)
        selection = root / "selection.json"
        select(jobs, kind, artwork, choices, selection)
        exported = root / "export"
        produced = export(jobs, kind, artwork, selection, exported)
        checked = None
        if binary_dir is not None:
            checked = inspect(jobs, kind, artwork, selection, exported,
                              root / "inspection", binary_dir)
            if checked["pdf_sha256"] != produced["pdf_sha256"]:
                raise ValueError("Inspection PDF identity differs")
        result = {
            "schema": "penny.print-draft-delivery/v1",
            "kind": kind, "pdf": "export/interior.pdf",
            "pdf_sha256": produced["pdf_sha256"], "pages": produced["pages"],
            "resolution_gate_pass": produced["resolution_gate_pass"],
            "independent_inspection": "not_run" if checked is None else "completed",
            "inspection_resolution_pass": None if checked is None else checked["resolution_gate_pass"],
            "geometry_and_render_pass": None if checked is None else checked["geometry_and_render_pass"],
            "state": "draft_awaiting_review", "print_ready": False,
            "owner_approved": False, "publication_authorized": False,
        }
        with (root / "delivery.json").open("x", encoding="utf-8") as target:
            json.dump(result, target, indent=2)
        return result
    except Exception:
        logger.exception("Print draft delivery stopped; no approval inferred")
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="stage", required=True)
    prep = sub.add_parser("prepare")
    for name in ("jobs", "kind", "checkpoint", "artwork"):
        prep.add_argument(name)
    prep.add_argument("--variants", type=int, choices=(1, 2), default=1)
    done = sub.add_parser("finish")
    for name in ("jobs", "kind", "artwork", "choices", "output"):
        done.add_argument(name)
    done.add_argument("--binary-dir")
    args = vars(parser.parse_args())
    stage = args.pop("stage")
    try:
        os.umask(0o077)
        result = prepare(**args) if stage == "prepare" else finish(**args)
        print(json.dumps(result, indent=2))
        return 0
    except Exception:
        logger.exception("Print draft operation failed")
        return 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
