"""Verify every original print candidate and calculate actual native density."""
import argparse
from hashlib import sha256
from io import BytesIO
import json
import logging
from pathlib import Path
from uuid import UUID

from scripts.print_story_contract import load_job, read_record, image_box, placement
from scripts.print_story_graph import print_graph
from scripts.export_story_interior import TARGET_DPI

logger = logging.getLogger(__name__)


def expected_candidates(job, report):
    """Old reports imply two variants; new reports bind an explicit count."""
    count = report.get("variants_per_asset", 2)
    if type(count) is not int or count not in (1, 2):
        raise ValueError("Invalid print candidate count")
    extras = report.get("alternate_assets", [])
    keys = [asset["id"] for asset in job["assets"]]
    if (type(extras) is not list or any(type(key) is not str for key in extras)
            or len(extras) != len(set(extras)) or not set(extras).issubset(keys)
            or (extras and count != 1)):
        raise ValueError("Invalid targeted alternate inventory")
    if extras and extras != [key for key in keys if key in extras]:
        raise ValueError("Targeted alternates must follow job order")
    return [(key, variant, 722001 + 2 * index + variant)
            for index, key in enumerate(keys)
            for variant in range(1, (2 if key in extras else count) + 1)]


def verify(jobs, kind, artwork):
    try:
        from PIL import Image
        job, digest = load_job(jobs, kind)
        root = Path(artwork).resolve(strict=True)
        report, report_hash = read_record(root / "report.json")
        if (report["schema"] != "penny.story-print-artwork/v1"
                or report["job_sha256"] != digest
                or report.get("method") is not None):
            raise ValueError("Expected original print artwork report for exact job")
        expected = expected_candidates(job, report)
        rows = report["candidates"]
        if len(rows) != len(expected):
            raise ValueError("Incomplete original candidate set")
        panels = {p["asset"]: p for page in job["layout"]["pages"] for p in page["panels"]}
        assets = {a["id"]: a for a in job["assets"]}
        seen, evidence = set(), []
        for row, (key, variant, seed) in zip(rows, expected):
            name = f"{key}-{variant}"
            if (row["asset"] != key or row["file"] != name + ".png"
                    or row["seed"] != seed or row["sha256"] in seen):
                raise ValueError("Candidate identity, seed or distinctness differs")
            UUID(row["prompt_id"])
            path = root / row["file"]
            if path.is_symlink() or not path.is_file():
                raise ValueError("Unsafe or missing original image")
            with path.open("rb") as src:
                raw = src.read(32 * 1024 * 1024 + 1)
            if len(raw) > 32 * 1024 * 1024 or sha256(raw).hexdigest() != row["sha256"]:
                raise ValueError("Original image bytes differ")
            _, size = print_graph(job, assets[key], panels[key], report["checkpoint"],
                                  seed, "qualification")
            if (row["width"], row["height"]) != size:
                raise ValueError("Candidate dimensions differ from graph")
            with Image.open(BytesIO(raw)) as image:
                if image.format != "PNG" or image.size != size or image.mode not in ("RGB","L"):
                    raise ValueError("Unexpected decoded image")
                image.load()
            _, dpi = placement(image_box(job["layout"], panels[key]), *size)
            seen.add(row["sha256"])
            evidence.append({"asset":key,"file":row["file"],"sha256":row["sha256"],
                             "native_dpi":round(dpi,2),"requires_enhancement":dpi<TARGET_DPI})
        if read_record(root / "report.json")[1] != report_hash:
            raise ValueError("Candidate report changed during verification")
        return {"schema":"penny.print-candidate-integrity/v1","job_sha256":digest,
                "report_sha256":report_hash,"candidates":evidence,
                "integrity_pass":True,"perceptual_review":"not_run",
                "native_accepted":False,"publication_authorized":False}
    except Exception:
        logger.exception("Print candidate verification refused")
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("jobs","kind","artwork"):
        parser.add_argument(name)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    print(json.dumps(verify(args.jobs,args.kind,args.artwork),indent=2))
