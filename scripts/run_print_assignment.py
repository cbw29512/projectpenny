"""Owner-side brief-to-print workflow with automatic bounded production learning."""
import argparse
import json
import logging
import os
from pathlib import Path
from time import monotonic

from penny.qc.private_record import open_private_root
from scripts.discover_print_history import discover
from scripts.generate_print_artwork import require_checkpoint
from scripts.plan_print_assignment import generate_plan, write
from scripts.print_brief_contract import validate_brief
from scripts.print_learning import scope
from scripts.print_story_contract import read_record, load_job
from scripts.produce_print_draft import preflight, produce

logger = logging.getLogger(__name__)


def inspect_assignment(brief, workspace, checkpoint, *, model_digest, binary_dir=None):
    """Read-only admission checks; inference stages still acquire their own lock."""
    try:
        validate_brief(brief)
        directory = Path(workspace).absolute()
        fd = open_private_root(directory)
        os.close(fd)
        root = directory / brief["id"]
        if root.exists() or root.is_symlink():
            raise FileExistsError("Existing assignment; use explicit revision reconciliation")
        versions = preflight(model_digest, binary_dir)
        require_checkpoint(checkpoint)
        profile = scope({"layout": brief}, brief["kind"], checkpoint, model_digest, versions)
        prior, history = discover(directory, profile, brief["id"])
        return root, versions, profile, prior, history
    except Exception:
        logger.exception("Assignment preflight refused")
        raise


def run(brief, workspace, checkpoint, *, model_digest, binary_dir=None):
    """Use one private workspace; preserve every stage and never overwrite a run."""
    try:
        started = monotonic()
        root, versions, profile, prior, history = inspect_assignment(
            brief, workspace, checkpoint, model_digest=model_digest, binary_dir=binary_dir)
        root.mkdir(mode=0o700, exist_ok=False)
        write(root / "assignment.json", {"schema": "penny.print-assignment/v1",
              "brief": brief, "learning_scope": profile, "prior_runs": prior,
              "historical_outcomes": history, "owner_approved": False})
        planned = generate_plan(brief, history, root / "plan", model_digest=model_digest)
        result = {"schema": "penny.print-assignment-result/v1",
                  "state": "blocked", "stage": "planning",
                  "prior_outcomes_used": len(history), "owner_approved": False,
                  "publication_authorized": False}
        if planned["compiled"]:
            jobs = root / "plan/jobs"
            job, digest = load_job(jobs, brief["kind"])
            if (planned["jobs"][brief["kind"] + ".json"] != digest
                    or scope(job, brief["kind"], checkpoint, model_digest, versions) != profile):
                raise ValueError("Compiled assignment differs from planning evidence")
            draft = produce(jobs, brief["kind"], checkpoint, root / "production",
                            model_digest=model_digest, binary_dir=binary_dir,
                            learn_from=prior, expected_history=history)
            result.update(state=draft["state"], stage="production",
                          production_result="production/result.json",
                          job_sha256=digest)
            if draft["state"] == "awaiting_owner":
                result.update(pdf="production/" + draft["pdf"], pdf_sha256=draft["pdf_sha256"])
        result["elapsed_seconds"] = round(monotonic() - started, 2)
        write(root / "result.json", result)
        return result
    except Exception:
        logger.exception("Brief-to-print assignment stopped; preserve evidence")
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("brief", "workspace", "checkpoint"):
        parser.add_argument(name)
    parser.add_argument("--model-digest", required=True)
    parser.add_argument("--binary-dir")
    parser.add_argument("--check-only", action="store_true")
    args = vars(parser.parse_args())
    try:
        os.umask(0o077)
        args["brief"], _ = read_record(args["brief"])
        if args.pop("check_only"):
            root, versions, _, prior, _ = inspect_assignment(**args)
            print(json.dumps({"state": "preflight_passed", "assignment": root.name,
                              "tools": versions, "prior_outcomes_available": len(prior),
                              "inference_started": False}, indent=2))
            return 0
        result = run(**args)
        print(json.dumps(result, indent=2))
        return 0 if result["state"] == "awaiting_owner" else 1
    except Exception:
        logger.exception("Print assignment failed")
        return 2


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
