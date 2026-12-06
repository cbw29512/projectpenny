"""Score already-exported Penny diagnostic sessions; never launches Hermes."""
import argparse
from hashlib import sha256
import json
import logging
import os
from pathlib import Path

from .producer_benchmark import cases, summarize
from .qc.ollama_transport import strict_json
from .qc.profile_session import bounded_read, extract, SESSION_ID

logger = logging.getLogger(__name__)


def score_exports(seed, directory, manifest, model):
    """Bind each case to one matching, tool-free producer session export."""
    try:
        fixtures = cases(seed)
        expected = {c.case_id: c for c in fixtures}
        if type(manifest) is not dict or set(manifest) != set(expected):
            raise ValueError("Expected a complete case-to-session manifest")
        ids = list(manifest.values())
        if any(type(s) is not str or not SESSION_ID.fullmatch(s) for s in ids):
            raise ValueError("Invalid session ID")
        if len(set(ids)) != len(ids):
            raise ValueError("Duplicate diagnostic session")
        root = Path(directory).resolve(strict=True)
        responses, provenance = [], {}
        for case in fixtures:
            session = manifest[case.case_id]
            path = root / (session + ".jsonl")
            if path.is_symlink() or not path.is_file():
                raise ValueError("Expected regular session export")
            before = sha256(bounded_read(path, 8 * 1024 * 1024)).hexdigest()
            raw, metadata = extract(path, session, case.prompt, model, profile="penny")
            after = sha256(bounded_read(path, 8 * 1024 * 1024)).hexdigest()
            if before != after:
                raise ValueError("Session export changed during scoring")
            responses.append((case.case_id, raw))
            provenance[case.case_id] = {**metadata, "export_sha256": before}
        result = summarize(fixtures, responses)
        # An exported session can establish response identity and content, not
        # permission enforcement, model residency, or a fresh live run.
        return {**result, "suite": "producer-export-pilot-v1",
                "profile": "penny", "model": model, "sessions": provenance,
                "live_runtime_qualified": False, "production_authorized": False}
    except Exception as exc:
        logger.error("Producer export scoring rejected (%s)", type(exc).__name__)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed-file", type=Path, required=True)
    parser.add_argument("--exports", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        os.umask(0o077)
        seed = bounded_read(args.seed_file, 32)
        manifest = strict_json(bounded_read(args.manifest, 16384))
        result = score_exports(seed, args.exports, manifest, "penny:latest")
        # Exclusive creation preserves the previous benchmark history.
        with args.output.open("x", encoding="utf-8") as stream:
            json.dump(result, stream, indent=2, allow_nan=False)
            stream.write("\n")
        print(f"Correct: {result['correct']}/{result['total']}; diagnostic only")
        return 0 if result["diagnostic_gate_pass"] else 1
    except Exception as exc:
        logger.error("Producer export diagnostic aborted (%s)", type(exc).__name__)
        return 2


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
