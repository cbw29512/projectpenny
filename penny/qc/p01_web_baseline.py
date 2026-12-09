"""Independent prospective WEB source baseline checks, without producer code.

This pure inspector consumes immutable bytes. It is not a native review
receipt and does not certify execution of the producer's validation script.
"""
from hashlib import sha256
import html
import logging
import re

from .ollama_transport import strict_json
from .p01_scripture_check import EDITION, MAX_BYTES, URL, inspect_chapter

logger = logging.getLogger(__name__)
MANIFEST = "scripture/source-manifest.json"
SOURCE = "scripture/source/GEN01.htm"
CANDIDATE = "scripture/genesis-01.json"
HISTORICAL_SPEC = "b5270b30a5f36888c61aab100f390de81eedcc6c"


def extract_snapshot(source):
    """Independently parse the pinned publisher's actual HTML verse layout."""
    raw = source.decode("utf-8")
    raw = re.sub(r'<a href="#FN\d+" class="notemark">.*?</a>', "", raw, flags=re.S)
    markers = list(re.finditer(r'<span class="verse" id="V(\d+)">(\d+)&#160;</span>', raw))
    if [(int(m[1]), int(m[2])) for m in markers] != [(n,n) for n in range(1,32)]:
        raise ValueError("Unexpected publisher verse markers")
    verses = {}
    for index, marker in enumerate(markers):
        end = markers[index+1].start() if index+1<len(markers) else raw.find("</div>",marker.end())
        if end < marker.end():
            raise ValueError("Missing publisher verse boundary")
        value = html.unescape(re.sub(r"<[^>]+>", " ", raw[marker.end():end]))
        verses[index+1] = " ".join(value.split())
    return verses


def inspect_baseline(candidate, manifest, source, comparison, *,
                     source_sha256, comparison_sha256):
    """Validate candidate and manifest against trusted publisher evidence.

    A corrupt or unsupported trusted source is an infrastructure block;
    a proven candidate or manifest discrepancy is an actionable finding.
    """
    try:
        if any(type(x) is not bytes or len(x)>MAX_BYTES for x in
               (candidate,manifest,source,comparison)):
            raise ValueError("Invalid bounded baseline inputs")
        if sha256(source).hexdigest()!=source_sha256:
            raise ValueError("Approved publisher source differs")
        report = inspect_chapter(candidate,comparison,
            reference_sha256=comparison_sha256,source_sha256=source_sha256)
        expected = extract_snapshot(source)
        # The two trusted source representations must agree independently.
        reference = strict_json(comparison)
        for row in reference["results"]:
            if sha256(expected[row["verse"]].encode("utf-8")).hexdigest()!=row["reference_sha256"]:
                raise ValueError("Pinned HTML and independent publisher comparison disagree")
        findings = list(report["findings"])
        if not findings:
            chapter = strict_json(candidate)
            for row in chapter["verses"]:
                if row["text"] != expected[row["verse"]]:
                    findings.append("source_exact_text:"+str(row["verse"]))
        try:
            doc = strict_json(manifest)
            if type(doc) is not dict:
                raise ValueError("Manifest must be an object")
        except (ValueError,RecursionError):
            doc = {}
            findings.append("invalid_manifest")
        fields = {"schema_version":1,"task":"P01","task_id":"t_15b3dc44",
                  "spec_revision":HISTORICAL_SPEC,"book":"Genesis","chapter":1,
                  "passage":"Genesis 1:1-31","verses_expected":31,
                  "verses_extracted":31,"output":CANDIDATE}
        for field,value in fields.items():
            if type(doc.get(field)) is not type(value) or doc[field]!=value:
                findings.append("manifest:"+field)
        src = doc.get("source")
        if (type(src) is not dict or src.get("url")!=URL
                or src.get("local_snapshot")!=SOURCE or src.get("sha256")!=source_sha256):
            findings.append("manifest:source")
        edition = doc.get("edition")
        if (type(edition) is not dict or edition.get("resolved_id")!=EDITION
                or edition.get("candidate")!="WEB Protestant, ENGWEBP"):
            findings.append("manifest:edition")
        raw = source.decode("utf-8")
        footnote_ids = sorted(re.findall(r'<p class="f" id="(FN\d+)">', raw))
        footnotes = doc.get("footnotes")
        if (type(footnotes) is not dict or type(footnotes.get("count")) is not int
                or footnotes.get("count")!=len(footnote_ids)
                or footnotes.get("ids")!=footnote_ids):
            findings.append("manifest:footnotes")
        history = doc.get("crossword_edition_reconciliation")
        if (type(history) is not dict or history.get("status")!="UNRESOLVED"
                or type(history.get("reason")) is not str or not history["reason"].strip()):
            findings.append("manifest:historical_status")
        return {**report,"schema":"penny.p01-web-baseline-inspection/v1",
                "manifest_sha256":sha256(manifest).hexdigest(),
                "status":"failed" if findings else "passed","findings":findings,
                "historical_crossword_reconciled":False,
                "producer_test_execution_verified":False}
    except Exception as exc:
        logger.warning("Independent WEB baseline inspection stopped (%s)",type(exc).__name__)
        raise
