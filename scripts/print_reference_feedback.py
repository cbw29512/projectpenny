"""Record explicit local feedback on exact reference-trial artwork.

Learning evidence only. Never native approval or publication authority.
"""
import argparse
from hashlib import sha256
import json
import logging
import os
from pathlib import Path
import re

from penny.qc.private_record import open_private_root, persist_private_record, read_private_record
from penny.qc.ollama_transport import strict_json
from scripts.compare_print_reference import inspect, digest

logger = logging.getLogger(__name__)
CRITERIA = ("identity", "anatomy", "action", "line_art", "composition")
GRADES = ("pass", "fail", "uncertain")
MAX_NOTE = 600


def identity(directory):
    root = Path(directory).absolute()
    fd = open_private_root(root)
    os.close(fd)
    _, result = inspect(root)
    result_hash = digest(root/"result.json")
    key = sha256(("penny.reference-feedback/v1:" + result_hash).encode()).hexdigest()
    return root, result, result_hash, key


def validate(row, result, result_hash):
    try:
        fields = {"schema", "result_sha256", "candidate_sha256", "grades",
                  "note", "source", "publication_authorized"}
        if (type(row) is not dict or set(row) != fields
                or row["schema"] != "penny.reference-feedback/v1"
                or row["result_sha256"] != result_hash
                or row["candidate_sha256"] != result["candidate_sha256"]
                or row["source"] != "local_owner_entry"
                or row["publication_authorized"] is not False
                or type(row["grades"]) is not dict or set(row["grades"]) != set(CRITERIA)
                or any(value not in GRADES for value in row["grades"].values())
                or type(row["note"]) is not str or not row["note"].strip()
                or len(row["note"]) > MAX_NOTE):
            raise ValueError("Invalid or mismatched reference feedback")
        return row
    except Exception:
        logger.exception("Reference feedback refused")
        raise


def capture(directory, *, candidate_sha256, grades, note):
    try:
        root, result, result_hash, key = identity(directory)
        if not re.fullmatch(r"[0-9a-f]{64}", candidate_sha256):
            raise ValueError("Require full candidate digest")
        row = validate({"schema": "penny.reference-feedback/v1",
                        "result_sha256": result_hash, "candidate_sha256": candidate_sha256,
                        "grades": grades, "note": note, "source": "local_owner_entry",
                        "publication_authorized": False}, result, result_hash)
        raw = json.dumps(row, sort_keys=True, ensure_ascii=False, allow_nan=False).encode()
        # Exact replay is harmless; a different review cannot overwrite this one.
        persist_private_record(root, key, raw)
        return row
    except Exception:
        logger.exception("Reference feedback not recorded")
        raise


def lesson(directory):
    """Summarize measured outcomes separately from owner-reported visual grades."""
    try:
        root, result, result_hash, key = identity(directory)
        trial, _ = inspect(root)
        try:
            raw = read_private_record(root, key, max_bytes=8192)
        except FileNotFoundError:
            feedback = None
        else:
            feedback = validate(strict_json(raw), result, result_hash)
        return {"schema": "penny.reference-lesson/v1", "result_sha256": result_hash,
                "candidate_sha256": result["candidate_sha256"], "model": trial["model"],
                "revision": trial["revision"], "reference_mode": trial.get("reference_mode", "dual"),
                "steps": trial["steps"], "seed": trial["seed"], "asset": trial["asset"],
                "elapsed_seconds": result["elapsed_seconds"],
                "mid_gray_percent": result["mid_gray_percent"], "technical_outcome": "completed",
                "owner_feedback": feedback, "publication_authorized": False}
    except Exception:
        logger.exception("Reference learning evidence unavailable")
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    show = sub.add_parser("show")
    show.add_argument("directory")
    save = sub.add_parser("capture")
    save.add_argument("directory")
    save.add_argument("--candidate-sha256", required=True)
    save.add_argument("--note", required=True)
    for name in CRITERIA:
        save.add_argument("--"+name, choices=GRADES, required=True)
    args = vars(parser.parse_args())
    try:
        os.umask(0o077)
        if args.pop("action") == "capture":
            args["grades"] = {name: args.pop(name) for name in CRITERIA}
            row = capture(**args)
        else:
            row = lesson(**args)
        print(json.dumps(row, indent=2))
        return 0
    except Exception:
        logger.exception("Reference feedback operation failed")
        return 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
