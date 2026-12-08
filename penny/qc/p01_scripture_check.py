"""Deterministic P01 check using a separately pinned private reference report.

A check result is not an authenticated QC receipt or a scheduler transition.
The trusted runner must supply the owner-approved reference digest, source
digest and candidate bytes. Never give the reference to the producer.
"""
import argparse
from hashlib import sha256
import json
import logging
from pathlib import Path

from .common import digest, exact_object
from .ollama_transport import strict_json
from .profile_session import bounded_read

logger = logging.getLogger(__name__)
MAX_BYTES = 1024 * 1024
EDITION = "web-protestant-engwebp"
URL = "https://ebible.org/engwebp/GEN01.htm"
REFERENCE_URL = "https://ebible.org/Scriptures/engwebp_vpl.zip"


def verify_reference(raw, expected_digest):
    """Pin the independent comparison report before trusting its verse hashes."""
    digest(expected_digest, "approved reference digest")
    if sha256(raw).hexdigest() != expected_digest:
        raise ValueError("Reference report digest mismatch")
    report = strict_json(raw)
    exact_object(report, ("edition", "reference_url", "reference_archive_sha256",
                          "candidate_sha256", "passed", "total", "failed_verses",
                          "results", "production_authorized"), "reference report")
    if (report["edition"] != "engwebp" or report["reference_url"] != REFERENCE_URL
            or report["total"] != 31 or report["passed"] != 31
            or report["failed_verses"] != [] or report["production_authorized"] is not False):
        raise ValueError("Reference report not the expected comparison")
    digest(report["reference_archive_sha256"], "reference archive digest")
    digest(report["candidate_sha256"], "historical comparison candidate digest")
    rows = report["results"]
    if type(rows) is not list or len(rows) != 31:
        raise ValueError("Incomplete reference")
    keys = {}
    for number, row in enumerate(rows, 1):
        exact_object(row, ("verse", "passed", "reference_sha256", "candidate_sha256"), "reference verse")
        if (type(row["verse"]) is not int or row["verse"] != number or row["passed"] is not True
                or row["reference_sha256"] != row["candidate_sha256"]):
            raise ValueError("Inconsistent reference verse")
        keys[number] = digest(row["reference_sha256"], "reference verse digest")
    return keys


def _report(candidate, reference_sha256, source_sha256, failures):
    """Report a proven artifact defect without treating it as a runner outage."""
    return {"schema": "penny-p01-check/v1", "candidate_sha256": sha256(candidate).hexdigest(),
            "reference_sha256": reference_sha256, "source_sha256": source_sha256,
            "status": "failed" if failures else "passed", "findings": failures,
            "production_authorized": False}


def inspect_chapter(candidate, reference, *, reference_sha256, source_sha256):
    """Return exact candidate identity and findings; no model calls or writes."""
    try:
        keys = verify_reference(reference, reference_sha256)
        digest(source_sha256, "approved source digest")
        # A corrupt trusted reference is a runner failure (above), whereas
        # malformed archived producer JSON is an evidenced artifact defect.
        # Keep these cases distinct so Hermes can return the same card for repair.
        if type(candidate) is not bytes or len(candidate) > MAX_BYTES:
            raise ValueError("Invalid candidate byte input")
        try:
            data = strict_json(candidate)
        except (ValueError, RecursionError):
            return _report(candidate, reference_sha256, source_sha256,
                           ["invalid_candidate_json"])
        failures = []
        if (type(data) is not dict or data.get("schema_version") != 1
                or data.get("kind") != "scripture-chapter" or data.get("book") != "Genesis"
                or type(data.get("chapter")) is not int or data["chapter"] != 1):
            failures.append("chapter_identity")
        if type(data) is not dict:
            data = {}
        edition = data.get("edition")
        source = data.get("source")
        if (type(edition) is not dict or edition.get("id") != EDITION
                or edition.get("source_url") != URL):
            failures.append("edition")
        if (type(source) is not dict or source.get("sha256") != source_sha256
                or source.get("local_path") != "scripture/source/GEN01.htm"):
            failures.append("source_identity")
        rows = data.get("verses")
        if type(rows) is not list:
            rows = []
        if len(rows) != 31:
            failures.append("verse_count")
        seen, ordered = set(), []
        for row in rows:
            if type(row) is not dict or type(row.get("verse")) is not int:
                failures.append("invalid_verse_record")
                continue
            n = row["verse"]
            ordered.append(n)
            if n not in keys or n in seen:
                failures.append(f"unexpected_or_duplicate_verse:{n}")
                continue
            seen.add(n)
            if row.get("ref") != f"1:{n}":
                failures.append(f"verse_reference:{n}")
            value = row.get("text")
            # Escaped unpaired Unicode surrogates are valid JSON parser input
            # but cannot represent valid UTF-8 scripture text.
            try:
                matches = (type(value) is str and bool(value.strip())
                    and sha256(" ".join(value.split()).encode("utf-8")).hexdigest() == keys[n])
            except UnicodeError:
                matches = False
            if not matches:
                failures.append(f"verse_text:{n}")
        for n in sorted(set(keys) - seen):
            failures.append(f"missing_verse:{n}")
        if ordered != list(range(1, 32)):
            failures.append("verse_sequence")
        return _report(candidate, reference_sha256, source_sha256, failures)
    except Exception as exc:
        logger.warning("P01 deterministic inspection unavailable (%s)", type(exc).__name__)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("candidate", "reference", "source", "output"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--reference-sha256", required=True)
    parser.add_argument("--source-sha256", required=True)
    args = parser.parse_args()
    try:
        import os
        os.umask(0o077)
        source = bounded_read(args.source, MAX_BYTES)
        if not source or sha256(source).hexdigest() != args.source_sha256:
            raise ValueError("Actual source bytes differ from approved digest")
        report = inspect_chapter(bounded_read(args.candidate, MAX_BYTES),
                                 bounded_read(args.reference, MAX_BYTES),
                                 reference_sha256=args.reference_sha256,
                                 source_sha256=args.source_sha256)
        with args.output.open("x", encoding="utf-8") as stream:
            json.dump(report, stream, indent=2, allow_nan=False)
            stream.write("\n")
        print(json.dumps(report, indent=2))
        return 0 if report["status"] == "passed" else 1
    except Exception as exc:
        logger.error("P01 check stopped (%s)", type(exc).__name__)
        return 2


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
