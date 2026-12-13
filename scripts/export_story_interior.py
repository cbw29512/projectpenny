"""Draft book interior exporter: exact selected artwork, no silent DPI inflation."""
import argparse
from hashlib import sha256
from io import BytesIO
import json
import logging
from pathlib import Path
import re

from scripts.print_story_contract import load_job, read_record, panel_box, image_box, placement

logger = logging.getLogger(__name__)
TARGET_DPI = 300


def checked_assets(job, digest, artwork, choices):
    try:
        from PIL import Image
        root = Path(artwork).resolve(strict=True)
        report, report_hash = read_record(root / "report.json")
        selection, selection_hash = read_record(choices)
        if (report["schema"] != "penny.story-print-artwork/v1" or report["job_sha256"] != digest
                or selection["schema"] != "penny.story-print-selection/v1"
                or selection["job_sha256"] != digest or selection["report_sha256"] != report_hash
                or [r["asset"] for r in selection["assets"]] != [a["id"] for a in job["assets"]]):
            raise ValueError("Selection not bound to complete exact job and report")
        result, seen = {}, set()
        for row in selection["assets"]:
            key, digest = row["asset"], row["sha256"]
            candidates = [c for c in report["candidates"]
                          if c["asset"] == key and c["sha256"] == digest]
            if len(candidates) != 1 or digest in seen:
                raise ValueError("Missing, ambiguous or duplicate selected artwork")
            seen.add(digest)
            item = candidates[0]
            if not re.fullmatch(re.escape(key) + r"-[12]\.png", item["file"]):
                raise ValueError("Invalid image path")
            path = root / item["file"]
            if path.is_symlink():
                raise ValueError("Symlinked image refused")
            with path.open("rb") as src:
                raw = src.read(32 * 1024 * 1024 + 1)
            if len(raw) > 32 * 1024 * 1024 or sha256(raw).hexdigest() != digest:
                raise ValueError("Selected image bytes changed")
            with Image.open(BytesIO(raw)) as image:
                if image.format != "PNG" or image.size != (item["width"], item["height"]):
                    raise ValueError("Image format/dimensions differ")
                image.load()
                if image.mode not in ("RGB", "L"):
                    raise ValueError("Unsupported print image mode")
                if job["kind"] == "coloring_book" and image.convert("L").getextrema()[0] >= 240:
                    raise ValueError("Blank coloring image")
            result[key] = (raw, item)
        return result, selection_hash
    except Exception:
        logger.exception("Book asset selection refused")
        raise


def caption_lines(caption, width, measure):
    # Initial Latin/English lettering only; refuse unsupported text instead of glyph loss.
    if any(ord(c) < 32 or ord(c) > 126 for c in caption):
        raise ValueError("Caption requires qualified Unicode font path")
    lines, line = [], ""
    for word in caption.split():
        candidate = (line + " " + word).strip()
        if measure(candidate) <= width - 12:
            line = candidate
        else:
            if not line or measure(word) > width - 12:
                raise ValueError("Caption word exceeds panel width")
            lines.append(line)
            line = word
    if line:
        lines.append(line)
    if len(lines) > 3:
        raise ValueError("Caption exceeds reserved space")
    return lines


def export(jobs, kind, artwork, choices, output):
    try:
        from reportlab.pdfgen.canvas import Canvas
        from reportlab.lib.utils import ImageReader
        from reportlab.pdfbase.pdfmetrics import stringWidth
        job, digest = load_job(jobs, kind)
        assets, selection_hash = checked_assets(job, digest, artwork, choices)
        layout = job["layout"]
        page_size = tuple(layout[k] * 72 / 1000 for k in ("trim_width_mils", "trim_height_mils"))
        placements = []
        for index, page in enumerate(layout["pages"], 1):
            for panel in page["panels"]:
                _, item = assets[panel["asset"]]
                box, dpi = placement(image_box(layout, panel), item["width"], item["height"])
                lines = caption_lines(panel["caption"], panel_box(layout, panel)[2],
                                      lambda s: stringWidth(s, "Helvetica", 10))
                placements.append({"page": index, "asset": panel["asset"], "box": box,
                                   "effective_dpi": round(dpi, 2), "dpi_pass": dpi >= TARGET_DPI,
                                   "caption_lines": lines, "sha256": item["sha256"]})
        root = Path(output)
        root.mkdir(mode=0o700, exist_ok=False)
        path = root / "interior.pdf"
        canvas = Canvas(str(path), pagesize=page_size, pageCompression=1)
        canvas.setTitle(job["title"])
        for index, page in enumerate(layout["pages"], 1):
            canvas.setFillColorRGB(1, 1, 1)
            canvas.rect(0, 0, *page_size, fill=1, stroke=0)
            for panel, record in zip(page["panels"], (r for r in placements if r["page"] == index)):
                raw, _ = assets[record["asset"]]
                canvas.drawImage(ImageReader(BytesIO(raw)), *record["box"])
                x, y, w, h = panel_box(layout, panel)
                if kind == "comic_book":
                    canvas.setStrokeColorRGB(0, 0, 0)
                    canvas.setLineWidth(0.6)
                    canvas.rect(x+0.3, y+0.3, w-0.6, h-0.6)
                canvas.setFillColorRGB(0, 0, 0)
                canvas.setFont("Helvetica", 10)
                for n, line in enumerate(record["caption_lines"]):
                    canvas.drawString(x + 6, y + 30 - 11*n, line)
            canvas.showPage()
        canvas.save()
        result = {"schema": "penny.story-print-export/v1", "job_sha256": digest,
                  "selection_sha256": selection_hash, "pdf_sha256": sha256(path.read_bytes()).hexdigest(),
                  "pages": len(layout["pages"]), "page_size_pt": page_size,
                  "target_dpi": TARGET_DPI, "placements": placements,
                  "resolution_gate_pass": all(r["dpi_pass"] for r in placements),
                  "final_page_review": "not_run", "print_ready": False,
                  "native_accepted": False, "publication_authorized": False}
        (root / "report.json").write_text(json.dumps(result, indent=2))
        return result
    except Exception:
        logger.exception("Draft interior export stopped")
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("jobs", "kind", "artwork", "choices", "output"):
        parser.add_argument(name)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    print(json.dumps(export(args.jobs, args.kind, args.artwork, args.choices, args.output), indent=2))
