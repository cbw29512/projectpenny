"""Bridge a verified continuity batch to the existing draft PDF exporter."""
import argparse
from hashlib import sha256
from io import BytesIO
import json
import logging
import os
from pathlib import Path

from scripts.compare_print_reference import inspect, digest
from scripts.export_story_interior import export
from scripts.plan_garden_continuity import build, fingerprint
from scripts.print_reference_fixture import SIZE
from scripts.print_story_contract import read_record
from scripts.render_garden_scene import completed
from scripts.trial_print_reference import write

logger = logging.getLogger(__name__)


def verified_rows(root, plan, water):
    """Recheck completed checkpoints without invoking a renderer."""
    try:
        root = Path(root).resolve(strict=True)
        saved, _ = read_record(root/"plan.json")
        report, report_hash = read_record(root/"result.json")
        if (saved != plan or report["schema"] != "penny.garden-continuity-result/v1"
                or report["plan_sha256"] != fingerprint(plan)
                or report["state"] != "awaiting_owner"
                or report["owner_approved"] is not False
                or report["publication_authorized"] is not False
                or report["visual_continuity_verified"] is not False):
            raise ValueError("Require exact completed continuity draft")
        rows = []
        for scene in plan["scenes"]:
            key = scene["asset"]
            if scene["method"] == "reuse_trial":
                directory = Path(water).absolute()
                _, result = inspect(directory)
                if (result["candidate_sha256"] != plan["water_candidate_sha256"]
                        or result["trial_sha256"] != plan["water_trial_sha256"]):
                    raise ValueError("Watering checkpoint changed")
            else:
                directory = root/key
                result = completed(directory, plan, scene)
            rows.append({"asset": key, "page": scene["page"], "method": scene["method"],
                         "candidate_path": str(directory/"candidate.png"),
                         **{k: result[k] for k in ("candidate_sha256", "trial_sha256",
                                                   "elapsed_seconds", "mid_gray_percent")}})
        if rows != report["scenes"] or len({r["candidate_sha256"] for r in rows}) != len(rows):
            raise ValueError("Continuity manifest does not match verified scenes")
        return rows, report_hash
    except Exception:
        logger.exception("Continuity assembly input refused")
        raise


def assemble(jobs, artwork, water, batch, output):
    try:
        from PIL import Image
        from pypdf import PdfReader
        plan = build(jobs, artwork, water)
        rows, source_hash = verified_rows(batch, plan, water)
        images = []
        for row in rows:
            path = Path(row["candidate_path"])
            raw = path.read_bytes()
            if len(raw) > 8*1024**2 or sha256(raw).hexdigest() != row["candidate_sha256"]:
                raise ValueError("Scene changed after checkpoint verification")
            with Image.open(BytesIO(raw)) as image:
                if image.format != "PNG" or image.size != SIZE or image.mode not in ("RGB","L"):
                    raise ValueError("Unsupported scene image")
                image.load()
            images.append((row, raw))
        root = Path(output).absolute()
        root.mkdir(mode=0o700, exist_ok=False)
        staged = root/"artwork"
        staged.mkdir(mode=0o700)
        candidates = []
        for row, raw in images:
            name = row["asset"]+"-1.png"
            with (staged/name).open("xb") as stream:
                stream.write(raw)
            candidates.append({"asset": row["asset"], "file": name,
                               "sha256": row["candidate_sha256"], "width": SIZE[0],
                               "height": SIZE[1], "source_trial_sha256": row["trial_sha256"]})
        # The existing PDF exporter checks exact byte hashes and selection order.
        # This is not an SDXL generation report and must not pass its verifier.
        write(staged/"report.json", {"schema": "penny.story-print-artwork/v1",
              "job_sha256": plan["job_sha256"], "method": "flux_continuity_draft",
              "continuity_result_sha256": source_hash, "candidates": candidates})
        selection = root/"selection.json"
        write(selection, {"schema": "penny.story-print-selection/v1",
              "job_sha256": plan["job_sha256"], "report_sha256": digest(staged/"report.json"),
              "assets": [{"asset": r["asset"], "sha256": r["candidate_sha256"]} for r in rows]})
        produced = export(jobs, "coloring_book", staged, selection, root/"export")
        pdf = root/"export/interior.pdf"
        reader = PdfReader(pdf, strict=True)
        if len(reader.pages) != len(rows) or sha256(pdf.read_bytes()).hexdigest() != produced["pdf_sha256"]:
            raise ValueError("PDF page count or identity mismatch")
        expected = produced["page_size_pt"]
        for page in reader.pages:
            if any(abs(a-b) > 0.01 for a,b in zip(
                    (float(page.mediabox.width), float(page.mediabox.height)), expected)):
                raise ValueError("PDF page size mismatch")
        report = {"schema": "penny.garden-draft-delivery/v1", "state": "awaiting_owner",
                  "continuity_result_sha256": source_hash, "pdf": "export/interior.pdf",
                  "pdf_sha256": produced["pdf_sha256"], "pages": len(reader.pages),
                  "resolution_gate_pass": produced["resolution_gate_pass"],
                  "effective_dpi": [r["effective_dpi"] for r in produced["placements"]],
                  "pdf_structure_verified": True, "final_page_review": "not_run",
                  "print_ready": False, "owner_approved": False, "publication_authorized": False}
        write(root/"delivery.json", report)
        return report
    except Exception:
        logger.exception("Draft assembly stopped; preserve evidence")
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("jobs", "artwork", "water", "batch", "output"):
        parser.add_argument(name)
    os.umask(0o077)
    logging.basicConfig(level=logging.INFO)
    print(json.dumps(assemble(**vars(parser.parse_args())), indent=2))
