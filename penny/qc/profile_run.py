"""Operator-run actual Hermes profile diagnostic; no production transitions."""
import argparse
from dataclasses import asdict
import fcntl
from hashlib import sha1, sha256
import json
import logging
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic

from .common import canonical_sha256, digest
from .exam_progress import ExamProgress
from .exam_runner import emit
from .ollama_transport import local_request
from .profile_exam import assess, find_case, prompt
from .profile_session import bounded_read, collect
from .semantic_exam import summarize
from .semantic_exam_cases import cases

logger = logging.getLogger(__name__)
MODEL = "penny:latest"
CONTEXT = 131072
SOUL_BLOB = "9d7fe8fe051eabccc05505aed141c588ead1d993"


def profile_fingerprint(root):
    soul = bounded_read(root / "SOUL.md", 1024 * 1024)
    # Match the exact reviewed instruction blob, not merely its filename.
    blob = sha1(b"blob " + str(len(soul)).encode("ascii") + b"\0" + soul).hexdigest()
    if blob != SOUL_BLOB:
        raise ValueError("Installed QC qualification identity differs")
    config = bounded_read(root / "config.yaml", 1024 * 1024)
    return {"soul_blob": blob, "config_sha256": sha256(config).hexdigest()}


def resident():
    rows = local_request("/api/ps", timeout=5, max_response_bytes=1024 * 1024)["models"]
    if type(rows) is not list or len(rows) != 1:
        raise ValueError("Expected the single existing resident model")
    row = rows[0]
    model_digest = digest(row.get("digest"), "resident model digest")
    if (row.get("name") != MODEL or row.get("context_length") != CONTEXT
            or model_digest != "f59c825126ddacf12ae0401b494080c9905982f22715cc887a40dbfb2c87ac70"):
        raise ValueError("Resident model/context differs from observed baseline")
    return {"model": MODEL, "digest": model_digest, "context": CONTEXT}


def run(root, output, selected, timeout, *, collector=collect,
        identity=profile_fingerprint, residency=resident):
    """Record every case before updating counts; abort on identity drift."""
    fixtures = cases()
    if len(selected) != 1 and tuple(selected) != fixtures:
        raise ValueError("Select one public case or the exact full suite")
    if type(timeout) is not int or not 1 <= timeout <= 300:
        raise ValueError("Invalid case timeout")
    baseline = identity(root)
    model = residency()
    progress = ExamProgress(root / "qc-exam-status.json", len(selected))
    rows, sessions = [], set()
    with Path(output).open("x", encoding="utf-8") as stream:
        emit(stream, {"event": "start", "run_id": progress.run_id,
                      "suite": "hermes-profile-v1", "profile": "qc",
                      "identity": baseline, "model": model,
                      "fixtures_sha256": canonical_sha256([asdict(c) for c in fixtures]),
                      "selected": [case.case_id for case in selected],
                      "timeout_seconds": timeout})
        try:
            for case in selected:
                if identity(root) != baseline or residency() != model:
                    raise ValueError("Pre-case model/profile identity changed")
                progress.begin(case.case_id)
                started = monotonic()
                with TemporaryDirectory(prefix="qc-case-", dir=root) as tmp:
                    content, metadata = collector(prompt(case), MODEL, tmp, timeout, progress.publish)
                if metadata["session_id"] in sessions:
                    raise ValueError("Duplicate examination session")
                sessions.add(metadata["session_id"])
                if identity(root) != baseline or residency() != model:
                    raise ValueError("Post-case model/profile identity changed")
                result = assess(case, content)
                result.update(session=metadata, elapsed_seconds=round(monotonic() - started, 3))
                rows.append(result)
                emit(stream, {"event": "case", **result})
                progress.record(result)
                print(f"{case.case_id}: {'PASS' if result['correct'] else 'FAIL'}", flush=True)
            final = summarize(rows, len(fixtures))
            final["pilot_pass"] = len(selected) == 1 and rows[0]["correct"]
            final["full_suite"] = tuple(selected) == fixtures
            final["diagnostic_gate_pass"] &= final["full_suite"]
            emit(stream, {"event": "summary", **final})
            progress.finish("completed")
            print(json.dumps(final, indent=2))
            return 0 if final["diagnostic_gate_pass"] or final["pilot_pass"] else 1
        except (Exception, KeyboardInterrupt) as exc:
            emit(stream, {"event": "abort", "error": type(exc).__name__})
            progress.finish("aborted")
            raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    selection = parser.add_mutually_exclusive_group(required=True)
    selection.add_argument("--case")
    selection.add_argument("--full", action="store_true")
    parser.add_argument("--output", required=True)
    parser.add_argument("--timeout", required=True, type=int)
    args = parser.parse_args()
    try:
        os.umask(0o077)
        root = Path.home() / ".hermes/profiles/qc"
        selected = cases() if args.full else (find_case(args.case),)
        # Exclusive operator diagnostic; not a second production scheduler.
        with (root / ".qc-exam.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return run(root, args.output, selected, args.timeout)
    except (Exception, KeyboardInterrupt) as exc:
        logger.error("Profile diagnostic aborted (%s)", type(exc).__name__)
        return 2


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
