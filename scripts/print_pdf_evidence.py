"""Parse actual Poppler evidence; do not trust the producer's resolution flags."""
import logging
import re

logger = logging.getLogger(__name__)


def verify_info(raw, pages, size):
    try:
        for label, expected in (("Pages", str(pages)), ("Encrypted", "no"),
                                ("JavaScript", "no"), ("Form", "none")):
            match = re.search(r"^" + label + r":\s*(.*?)\s*$", raw, re.M)
            if not match or match.group(1) != expected:
                raise ValueError(f"Unexpected PDF {label}")
        for page in range(1, pages + 1):
            for name in ("MediaBox", "CropBox", "TrimBox"):
                # pdfinfo -f 1 -l N -box includes page numbers, including N=1.
                pattern = rf"^Page\s+{page}\s+{name}:\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s*$"
                match = re.search(pattern, raw, re.M)
                if not match or any(abs(float(a)-b)>0.02 for a,b in zip(match.groups(), (0,0,*size))):
                    raise ValueError(f"Unexpected {name} on page {page}")
            if not re.search(rf"^Page\s+{page}\s+rot:\s+0\s*$", raw, re.M):
                raise ValueError("Unexpected page rotation")
    except Exception:
        logger.exception("PDF page geometry rejected")
        raise


def image_records(raw, expected):
    try:
        images = []
        for line in raw.splitlines()[2:]:
            fields = line.split()
            if not fields:
                continue
            if len(fields) < 16 or fields[2] != "image":
                raise ValueError("Unexpected embedded PDF image type")
            page, width, height, xppi, yppi = map(int, (fields[0], fields[3], fields[4],
                                                        fields[12], fields[13]))
            images.append({"page": page, "width": width, "height": height,
                           "x_ppi": xppi, "y_ppi": yppi})
        if len(images) != len(expected):
            raise ValueError("Embedded image count differs from layout")
        for image, item in zip(images, expected):
            if (image["page"], image["width"], image["height"]) != (
                    item["page"], item["width"], item["height"]):
                raise ValueError("Embedded image geometry differs from selected source")
            if any(abs(image[k]-item["effective_dpi"])>1.1 for k in ("x_ppi","y_ppi")):
                raise ValueError("Embedded image resolution differs from expected placement")
        return images
    except Exception:
        logger.exception("PDF image evidence rejected")
        raise


def normalized(text):
    return " ".join(text.split())
