"""Local owner-entered feedback bound to a private, exact print draft.

This is learning evidence, not authenticated native approval or release authority.
"""
import argparse
from hashlib import sha256
import json
import logging
import os
from pathlib import Path

from penny.qc.private_record import open_private_root, persist_private_record, read_private_record
from penny.qc.ollama_transport import strict_json
from scripts.print_story_contract import read_record

logger = logging.getLogger(__name__)
MAX_NOTE = 600
MAX_PDF = 512 * 1024**2


def load_run(directory):
    try:
        root = Path(directory).absolute()
        fd = open_private_root(root)
        os.close(fd)
        for name in ("assignment.json", "result.json"):
            path = root / name
            if path.is_symlink() or not path.is_file():
                raise ValueError("Unsafe production record")
        assignment, _ = read_record(root / "assignment.json")
        result, digest = read_record(root / "result.json")
        if (assignment.get("schema") != "penny.print-production/v1"
                or result.get("schema") != "penny.print-production-result/v1"
                or assignment.get("job_sha256") != result.get("job_sha256")
                or result.get("state") not in ("awaiting_owner", "blocked")
                or result.get("owner_approved") is not False):
            raise ValueError("Not an exact completed print production result")
        return root, assignment, result, digest
    except Exception:
        logger.exception("Production learning source refused")
        raise


def pdf_identity(root, result):
    try:
        if result["state"] != "awaiting_owner" or result.get("pdf") != "draft/export/interior.pdf":
            raise ValueError("No delivered draft PDF to review")
        path = root / result["pdf"]
        if path.resolve(strict=True) != path or not path.is_file():
            raise ValueError("Unsafe draft PDF")
        size = path.stat().st_size
        if not 0 < size <= MAX_PDF:
            raise ValueError("Draft PDF size outside review bound")
        digest = sha256()
        count = 0
        with path.open("rb") as source:
            for chunk in iter(lambda: source.read(1024**2), b""):
                count += len(chunk)
                if count > MAX_PDF:
                    raise ValueError("Draft PDF exceeds review bound")
                digest.update(chunk)
        if count != size or digest.hexdigest() != result["pdf_sha256"]:
            raise ValueError("Draft PDF differs from delivery result")
        return digest.hexdigest()
    except Exception:
        logger.exception("Draft identity refused")
        raise


def feedback_key(result_hash):
    return sha256(("penny.print-feedback/v1:" + result_hash).encode()).hexdigest()


def validate_feedback(row, result_hash, pdf_hash):
    if (type(row) is not dict or set(row) != {"schema", "result_sha256", "pdf_sha256",
            "decision", "note", "source", "publication_authorized"}
            or row["schema"] != "penny.print-feedback/v1"
            or row["result_sha256"] != result_hash or row["pdf_sha256"] != pdf_hash
            or row["decision"] not in ("accepted", "changes_requested")
            or type(row["note"]) is not str or not row["note"].strip() or len(row["note"]) > MAX_NOTE
            or row["source"] != "local_owner_entry" or row["publication_authorized"] is not False):
        raise ValueError("Invalid feedback record")
    return row


def capture(directory, *, pdf_sha256, decision, note):
    try:
        root, _, result, result_hash = load_run(directory)
        if pdf_identity(root, result) != pdf_sha256:
            raise ValueError("Feedback targets a different artifact")
        row = validate_feedback({"schema": "penny.print-feedback/v1",
                  "result_sha256": result_hash, "pdf_sha256": pdf_sha256,
                  "decision": decision, "note": note, "source": "local_owner_entry",
                  "publication_authorized": False}, result_hash, pdf_sha256)
        key = feedback_key(result_hash)
        persist_private_record(root, key, json.dumps(row, ensure_ascii=False,
                               sort_keys=True, allow_nan=False).encode(), require_new=True)
        return row
    except Exception:
        logger.exception("Feedback not recorded; retain prior evidence")
        raise


def read_feedback(root, result, result_hash):
    try:
        raw = read_private_record(root, feedback_key(result_hash), max_bytes=8192)
    except FileNotFoundError:
        return None
    try:
        return validate_feedback(strict_json(raw), result_hash, pdf_identity(root, result))
    except Exception:
        logger.exception("Historical feedback refused")
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory")
    parser.add_argument("--pdf-sha256", required=True)
    parser.add_argument("--decision", choices=("accepted", "changes_requested"), required=True)
    parser.add_argument("--note", required=True)
    try:
        os.umask(0o077)
        print(json.dumps(capture(**vars(parser.parse_args())), indent=2))
        return 0
    except Exception:
        logger.exception("Owner feedback command failed")
        return 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
