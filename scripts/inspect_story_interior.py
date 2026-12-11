"""Render and inspect every exported interior page using independent Poppler tools."""
import argparse
from hashlib import sha256
from io import BytesIO
import json
import logging
import math
from pathlib import Path
import subprocess

from scripts.print_story_contract import load_job, read_record, image_box, placement
from scripts.export_story_interior import checked_assets, TARGET_DPI
from scripts.print_pdf_evidence import verify_info, image_records, normalized

logger = logging.getLogger(__name__)
DPI = 150
MAX_PDF = 512 * 1024 * 1024


def run(binary_dir, executable, args):
    try:
        binary = Path(binary_dir) / executable
        if not binary.is_absolute() or not binary.is_file():
            raise ValueError(f"Missing explicit inspection tool: {executable}")
        result = subprocess.run([str(binary), *map(str,args)], check=True,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                timeout=120, env={"PATH": "/usr/bin:/bin", "LC_ALL":"C"})
        if result.stderr or len(result.stdout)>2*1024*1024:
            raise ValueError(f"Unexpected {executable} diagnostic or output size")
        return result.stdout.decode("utf-8")
    except Exception:
        logger.exception("Independent PDF tool failed: %s", executable)
        raise


def pixel_checks(path, layout):
    try:
        from PIL import Image, ImageChops
        with Image.open(path) as image:
            image.load()
            rgb = image.convert("RGB")
            expected = [math.ceil(layout[k] * DPI / 1000)
                        for k in ("trim_width_mils", "trim_height_mils")]
            if any(abs(a-b)>1 for a,b in zip(rgb.size, expected)):
                raise ValueError("Rendered dimensions differ from trim size")
            # Two pixels of tolerance for antialiasing on exact margin edges.
            margin = max(0, math.floor(layout["margin_mils"]*DPI/1000)-2)
            w,h = rgb.size
            strips = [(0,0,w,margin), (0,h-margin,w,h),
                      (0,margin,margin,h-margin), (w-margin,margin,w,h-margin)]
            safe = all(min(channel[0] for channel in rgb.crop(box).getextrema()) >= 250
                       for box in strips if box[0]<box[2] and box[1]<box[3])
            gray = rgb.convert("L")
            ink = sum(gray.histogram()[:240])
            if ink < 10 or not safe:
                raise ValueError("Blank page or ink outside print-safe area")
            return {"width":w, "height":h, "ink_pixels":ink, "safe_margins":safe}
    except Exception:
        logger.exception("Rendered page inspection failed")
        raise


def inspect(jobs, kind, artwork, choices, exported, output, binary_dir):
    try:
        job, digest = load_job(jobs, kind)
        assets, selection_hash = checked_assets(job, digest, artwork, choices)
        root = Path(exported).resolve(strict=True)
        pdf = root / "interior.pdf"
        report, _ = read_record(root / "report.json")
        if pdf.is_symlink() or not 0 < pdf.stat().st_size <= MAX_PDF:
            raise ValueError("Unsafe or oversized PDF")
        pdf_hash = sha256(pdf.read_bytes()).hexdigest()
        if (report["schema"] != "penny.story-print-export/v1"
                or report["job_sha256"] != digest or report["selection_sha256"] != selection_hash
                or report["pdf_sha256"] != pdf_hash):
            raise ValueError("PDF differs from exact export provenance")
        layout = job["layout"]
        size = tuple(layout[k]*72/1000 for k in ("trim_width_mils","trim_height_mils"))
        pages = layout["pages"]
        expected = []
        for index,page in enumerate(pages,1):
            for panel in page["panels"]:
                _,item = assets[panel["asset"]]
                _,dpi = placement(image_box(layout,panel), item["width"],item["height"])
                expected.append({"page":index,"width":item["width"],"height":item["height"],
                                 "asset":panel["asset"],"effective_dpi":dpi})
        verify_info(run(binary_dir,"pdfinfo",["-f",1,"-l",len(pages),"-box",pdf]),len(pages),size)
        images = image_records(run(binary_dir,"pdfimages",["-list",pdf]),expected)
        dest = Path(output)
        dest.mkdir(mode=0o700, exist_ok=False)
        evidence=[]
        for index,page in enumerate(pages,1):
            text = run(binary_dir,"pdftotext",["-raw","-f",index,"-l",index,pdf,"-"])
            if normalized(text) != normalized(" ".join(p["caption"] for p in page["panels"])):
                raise ValueError(f"Printed text differs on page {index}")
            prefix = dest / f"page-{index:03d}"
            run(binary_dir,"pdftoppm",["-f",index,"-l",index,"-r",DPI,"-png","-singlefile",pdf,prefix])
            png = prefix.with_suffix(".png")
            evidence.append({"page":index,"file":png.name,"sha256":sha256(png.read_bytes()).hexdigest(),
                             **pixel_checks(png,layout)})
        if sha256(pdf.read_bytes()).hexdigest()!=pdf_hash:
            raise ValueError("PDF changed during inspection")
        result={"schema":"penny.story-print-inspection/v1","job_sha256":digest,
                "pdf_sha256":pdf_hash,"selection_sha256":selection_hash,
                "pages":evidence,"embedded_images":images,
                "resolution_gate_pass":all(min(i["x_ppi"],i["y_ppi"])>=TARGET_DPI
                    and e["effective_dpi"]>=TARGET_DPI for i,e in zip(images,expected)),
                "geometry_and_render_pass":True,"perceptual_review":"not_run",
                "print_ready":False,"native_accepted":False,"publication_authorized":False}
        (dest/"report.json").write_text(json.dumps(result,indent=2))
        return result
    except Exception:
        logger.exception("Independent print inspection stopped; no final acceptance")
        raise


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("jobs","kind","artwork","choices","exported","output","binary_dir"):
        parser.add_argument(name)
    args=parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    print(json.dumps(inspect(args.jobs,args.kind,args.artwork,args.choices,args.exported,
                             args.output,args.binary_dir),indent=2))
