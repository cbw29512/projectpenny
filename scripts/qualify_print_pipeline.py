"""Exercise both real PDF export/inspection paths with synthetic artwork only.

No model inference, service calls, package installation or production approval.
Run in an isolated environment with Pillow, ReportLab and Poppler installed.
"""
import argparse
from hashlib import sha256
import json
import logging
from pathlib import Path

from scripts.visual_story_compile import compile_project
from scripts.print_story_contract import load_job
from scripts.export_story_interior import export
from scripts.inspect_story_interior import inspect

logger = logging.getLogger(__name__)
PROJECT = Path(__file__).resolve().parents[1] / "examples/visual_story/lighthouse.json"


def fixture(jobs, kind, output):
    try:
        from PIL import Image, ImageDraw
        job, digest = load_job(jobs, kind)
        root = Path(output)
        root.mkdir(mode=0o700, exist_ok=False)
        records = []
        for index, asset in enumerate(job["assets"]):
            # Native synthetic pixels, not enlarged SDXL output. Distinct
            # geometry gives each page a different verified source hash.
            width, height = (2400, 3200) if kind == "coloring_book" else (2400, 1800)
            image = Image.new("RGB", (width, height), "white")
            draw = ImageDraw.Draw(image)
            inset = 200 + 40 * index
            fill = None if kind == "coloring_book" else "#94B8D4"
            draw.ellipse((inset, inset, width-inset, height-inset),
                         outline="black", width=18, fill=fill)
            name = asset["id"] + "-1.png"
            path = root / name
            image.save(path, format="PNG")
            records.append({"asset": asset["id"], "file": name,
                            "sha256": sha256(path.read_bytes()).hexdigest(),
                            "width": width, "height": height})
        report = root / "report.json"
        report.write_text(json.dumps({"schema":"penny.story-print-artwork/v1",
                                      "job_sha256":digest,"candidates":records,
                                      "creative_approved":False}, indent=2))
        selection = root / "selection.json"
        selection.write_text(json.dumps({"schema":"penny.story-print-selection/v1",
                                         "job_sha256":digest,
                                         "report_sha256":sha256(report.read_bytes()).hexdigest(),
                                         "assets":[{"asset":r["asset"],"sha256":r["sha256"]}
                                                   for r in records]}, indent=2))
        return selection
    except Exception:
        logger.exception("Synthetic print fixture failed")
        raise


def qualify(output, binary_dir):
    try:
        root = Path(output).resolve()
        root.mkdir(mode=0o700, exist_ok=False)
        jobs = root / "jobs"
        compile_project(PROJECT, jobs)
        results = {}
        for kind in ("coloring_book", "comic_book"):
            art = root / (kind + "-fixture")
            selection = fixture(jobs, kind, art)
            exported = root / (kind + "-export")
            evidence = root / (kind + "-inspection")
            produced = export(jobs, kind, art, selection, exported)
            checked = inspect(jobs, kind, art, selection, exported, evidence, binary_dir)
            if (not produced["resolution_gate_pass"] or not checked["resolution_gate_pass"]
                    or not checked["geometry_and_render_pass"]
                    or checked["pdf_sha256"] != produced["pdf_sha256"]
                    or checked["print_ready"] or checked["native_accepted"]):
                raise ValueError("Synthetic print qualification gate failed")
            results[kind] = {"pdf_sha256":checked["pdf_sha256"],
                             "pages":len(checked["pages"]),
                             "resolution_gate_pass":True,
                             "geometry_and_render_pass":True}
        result = {"schema":"penny.synthetic-print-qualification/v1",
                  "results":results,"synthetic_only":True,
                  "actual_artwork_review":"not_run","native_accepted":False,
                  "publication_authorized":False}
        (root / "qualification.json").write_text(json.dumps(result, indent=2))
        return result
    except Exception:
        logger.exception("Print pipeline qualification stopped; evidence retained")
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output")
    parser.add_argument("binary_dir")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    print(json.dumps(qualify(args.output,args.binary_dir),indent=2))
