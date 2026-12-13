"""Stage the existing calculator policy from explicit owner-approved inputs.

No release, no task modification, no generated commissioning or product edits.
Reuse the existing private record, workspace snapshot and held provisioner.
"""
import argparse
from hashlib import sha256
import logging
import os
from pathlib import Path
import sys

# Isolated CLI invocation must import these exact checked-out helpers.
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
from stage_p01_policy_candidate import private_input
from provision_native_production_policy import check_task, check_disjoint
from penny.qc.calculator_policy_candidate import prepare_candidate, TASK
from penny.qc.calculator_suite import PATHS
from penny.qc.browser_credentials import browser_key
from penny.qc.browser_ssh import parse_browser_link
from penny.qc.browser_commissioning import parse_commissioning, verify_credentials
from penny.qc.browser_credentials import BrowserReference
from penny.qc.common import canonical_sha256, ValidationLimits
from penny.qc.ollama_transport import strict_json
from penny.qc.private_record import open_private_root, persist_private_record
from penny.qc.workspace_capture import snapshot_workspace

logger = logging.getLogger(__name__)


def stage_candidate(*, stage, root, deployment, contract, credential, commissioning,
                    diagnostic, host_isolation, reviewer_isolation, home):
    """Validate actual board state and exact owner evidence before staging bytes."""
    try:
        os.close(open_private_root(stage))
        db = home / ".hermes/kanban/boards/penny-business/kanban.db"
        if deployment["db"] != str(db.resolve(strict=True)):
            raise ValueError("Calculator deployment must use existing business board")
        workspace = deployment["workspace"]
        # A broad legacy Penny workspace would expose unrelated products to
        # this producer. Bind the existing native card to its product directory.
        target = home / "Penny/products/profit-calculator"
        if workspace != str(target) or target.resolve(strict=True) != target:
            raise ValueError("Narrow the held calculator workspace before staging")
        check_task(db, TASK, workspace)
        reviewer = root.parent / ".penny-browser-reviewer"
        protected = (root, reviewer, db, workspace, *(deployment[n] for n in
                     ("archive_root", "log_root", "receipt_root", "good_root")))
        check_disjoint(stage, *protected)
        for path in (root, reviewer, *(Path(deployment[n]) for n in
                     ("archive_root", "log_root", "receipt_root", "good_root"))):
            os.close(open_private_root(path))
        proofs = (("diagnostic_sha256", diagnostic),
                  ("host_isolation_sha256", host_isolation),
                  ("reviewer_isolation_sha256", reviewer_isolation))
        for name, raw in proofs:
            if not raw or sha256(raw).hexdigest() != commissioning[name]:
                raise ValueError("Approved commissioning evidence digest differs: " + name)
        artifacts = snapshot_workspace(workspace, PATHS,
                                      limits=ValidationLimits(**deployment["limits"]))
        raw, credential_raw, report = prepare_candidate(
            deployment=deployment, contract=contract, artifacts=artifacts,
            credential=credential, commissioning=commissioning, policy_root=root)
        ref = BrowserReference(TASK, report["credential_sha256"], reviewer)
        approved = parse_commissioning(commissioning, ref)
        cfg = parse_browser_link(credential["link"], protected_paths=(*protected, stage))
        verify_credentials(approved, cfg)
        check_task(db, TASK, workspace)
        persist_private_record(stage, browser_key(TASK), credential_raw)
        key = canonical_sha256({"board":"penny-business", "task_id":TASK})
        persist_private_record(stage, key, raw)
        return report
    except Exception as exc:
        logger.warning("Calculator candidate staging refused (%s)", type(exc).__name__)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("stage", "deployment", "contract", "credential", "commissioning",
                 "diagnostic", "host-isolation", "reviewer-isolation"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    try:
        if sys.platform != "darwin":
            raise ValueError("MacBook owner staging only")
        os.umask(0o077)
        home = Path.home().resolve(strict=True)
        root = home / ".penny-native"
        # Evidence and approval inputs are private owner files, not workspace
        # artifacts; their byte identities are checked before writing anything.
        inputs = {name: private_input(getattr(args, name), 8*1024*1024)
                  for name in ("deployment", "contract", "credential", "commissioning",
                               "diagnostic", "host_isolation", "reviewer_isolation")}
        deployment = strict_json(inputs["deployment"])
        protected = (root, root.parent / ".penny-browser-reviewer", deployment["db"],
                     deployment["workspace"], *(deployment[k] for k in
                     ("archive_root", "log_root", "receipt_root", "good_root")))
        for name in inputs:
            check_disjoint(getattr(args, name), *protected)
        report = stage_candidate(stage=args.stage, root=root, home=home,
            deployment=deployment, contract=strict_json(inputs["contract"]),
            credential=strict_json(inputs["credential"]),
            commissioning=strict_json(inputs["commissioning"]),
            diagnostic=inputs["diagnostic"], host_isolation=inputs["host_isolation"],
            reviewer_isolation=inputs["reviewer_isolation"])
        print("CALCULATOR CANDIDATE STAGED; NO CARD RELEASED")
        print("Owner review digest:", report["policy_sha256"])
        print("Existing calculator digest:", report["artifact_sha256"])
        return 0
    except Exception as exc:
        logger.error("Calculator staging stopped (%s)", type(exc).__name__)
        return 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
