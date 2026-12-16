"""Render alternates only for explicitly rejected print assets, in a new revision."""
import argparse
from hashlib import sha256
import json
import logging
import os
from pathlib import Path
from uuid import uuid4

from penny.qc.macbook_admission import worker_slot
from scripts.generate_print_artwork import render_candidate, checkpoint_report, require_checkpoint
from scripts.local_comfy_client import request
from scripts.print_story_contract import load_job, read_record
from scripts.run_print_draft import require_idle
from scripts.print_correction import correction_plan
from scripts.verify_print_candidates import verify, expected_candidates

logger = logging.getLogger(__name__)


def repair_plan(job, report, requested):
    """Preserve existing candidates and schedule only unused alternate slots."""
    try:
        keys = [a["id"] for a in job["assets"]]
        expected_candidates(job, report)
        if report.get("variants_per_asset", 2) != 1:
            raise ValueError("Targeted alternates require a lean original set")
        prior = report.get("alternate_assets", [])
        if (type(requested) is not list or not requested
                or any(type(k) is not str for k in requested)
                or len(requested) != len(set(requested))
                or not set(requested).issubset(keys)
                or set(requested).intersection(prior)):
            raise ValueError("Request distinct known assets without existing alternates")
        combined = [key for key in keys if key in prior or key in requested]
        scheduled = [(i, key) for i, key in enumerate(keys) if key in requested]
        return combined, scheduled
    except Exception:
        logger.exception("Targeted alternate plan refused")
        raise


def copy_candidate(source, destination, row):
    # Recheck the exact bytes after verifying the source report; never link
    # mutable source images into a new revision.
    try:
        path = source / row["file"]
        if path.is_symlink():
            raise ValueError("Symlinked source candidate refused")
        with path.open("rb") as stream:
            raw = stream.read(32 * 1024**2 + 1)
        if len(raw) > 32 * 1024**2 or sha256(raw).hexdigest() != row["sha256"]:
            raise ValueError("Source image changed")
        with (destination / row["file"]).open("xb") as stream:
            stream.write(raw)
    except Exception:
        logger.exception("Candidate reuse stopped")
        raise


def repair(jobs, kind, artwork, output, assets, *, source_sha256, review_dir=None, model_digest=None):
    """One alternate per requested asset; retain original candidates and evidence."""
    try:
        source = Path(artwork).resolve(strict=True)
        root = Path(output)
        job, digest = load_job(jobs, kind)
        evidence = verify(jobs, kind, source)
        report, report_hash = read_record(source / "report.json")
        if report_hash != source_sha256 or report_hash != evidence["report_sha256"]:
            raise ValueError("Stale source revision")
        combined, scheduled = repair_plan(job, report, assets)
        checkpoint = report["checkpoint"]
        corrections = (correction_plan(review_dir, evidence, model_digest, assets)
                       if review_dir is not None else {})
        with worker_slot("penny"):
            require_idle()
            require_checkpoint(checkpoint, request)
            root.mkdir(mode=0o700, exist_ok=False)
            result = {**report, "alternate_assets": combined,
                      "source_report_sha256": report_hash, "candidates": [],
                      "creative_approved": False, "native_accepted": False,
                      "publication_authorized": False}
            if result["job_sha256"] != digest:
                raise ValueError("Job identity changed")
            if corrections:
                result["corrections"] = {**report.get("corrections", {}), **corrections}
            rows = {}
            for row in report["candidates"]:
                copy_candidate(source, root, row)
                rows[row["file"]] = row
            panels = {p["asset"]: p for page in job["layout"]["pages"] for p in page["panels"]}
            run = uuid4().hex

            def save():
                result["candidates"] = [
                    rows[name] for key, variant, _ in expected_candidates(job, result)
                    if (name := f"{key}-{variant}.png") in rows]
                checkpoint_report(root, result)

            save()
            for index, key in scheduled:
                options = {"correction": corrections[key]} if key in corrections else {}
                row = render_candidate(job, job["assets"][index], panels[key],
                                       checkpoint, index, 2, root, run, **options)
                rows[row["file"]] = row
                save()
            if read_record(source / "report.json")[1] != report_hash:
                raise ValueError("Source report changed during repair")
            checked = verify(jobs, kind, root)
        return {**checked, "rendered_alternates": len(scheduled),
                "reused_candidates": len(report["candidates"])}
    except Exception:
        logger.exception("Targeted repair stopped; keep previous revision and partial evidence")
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("jobs", "kind", "artwork", "output"):
        parser.add_argument(name)
    parser.add_argument("--asset", action="append", required=True, dest="assets")
    parser.add_argument("--source-sha256", required=True)
    parser.add_argument("--review-dir")
    parser.add_argument("--model-digest")
    try:
        os.umask(0o077)
        print(json.dumps(repair(**vars(parser.parse_args())), indent=2))
        return 0
    except Exception:
        logger.exception("Targeted alternate operation failed")
        return 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
