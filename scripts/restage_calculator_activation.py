"""Restage the existing calculator using its physically qualified package limits.

Owner-only preparation: no live policy publication or task release. Reuses
the existing MacBook evidence, model and storage; no new runtime dependency.
"""
from contextlib import closing
from dataclasses import asdict, replace
from hashlib import sha256
import json
import logging
import os
from pathlib import Path
import sqlite3
import sys
from tempfile import mkdtemp

from stage_calculator_policy import stage_candidate
from stage_p01_policy_candidate import private_input
from penny.qc.calculator_contract import calculator_contract, TASK
from penny.qc.common import canonical_bytes, ValidationLimits
from penny.qc.bound_runtime_policy import load_policy
from penny.qc.semantic_adapter import prepare_inspection
from penny.qc.execution_criteria import validate_criterion_partition

logger = logging.getLogger(__name__)
REV = "604fb91c3e69ce08c17d2a49d7ce1f0b669ed9ae"


def calculator_limits():
    """Exact limits used by the successful physical calculator package check."""
    return ValidationLimits(262144,8,262144,524288,32,32,32,32,32,1000,240)


def main():
    try:
        if sys.platform != "darwin":
            raise ValueError("MacBook owner staging only")
        os.umask(0o077)
        home=Path.home().resolve(strict=True)
        sys.path.insert(0,str(home/".hermes/hermes-agent"))
        from hermes_cli import kanban_db as kb
        baseline=load_policy("t_15b3dc44")
        contract=calculator_contract()
        limits=calculator_limits()
        validate_criterion_partition(dict(contract["criteria"]),contract["semantic_map"],
                                     contract["execution_map"],limits=limits)
        print("Inherited P01 max_criteria:",baseline.limits.max_criteria,flush=True)
        print("Calculator max_criteria:",limits.max_criteria,flush=True)
        workspace=home/"Penny/products/profit-calculator"
        browser=home/".penny-browser-link"
        evidence=home/"penny-browser-commission.BbuZy261"
        diagnostic=private_input(evidence/"diagnostic.json",1048576)
        host=private_input(evidence/"host-isolation.json",1048576)
        reviewer=private_input(home/"penny-workspace-repair.yEFibaos"/
                               "reviewer-boundary.json",1048576)
        d,h,r=map(json.loads,(diagnostic,host,reviewer))
        if (d["runtime_revision"]!=REV or d["cases"]!=20
                or d["origin_authenticated"] is not True
                or h["protocol_revision"]!=REV or h["ssh_restrictions_verified"] is not True
                or h["sudo_scope_verified"] is not True
                or r["installed_policy_verified"] is not True or r["task_id"]!=TASK
                or r["file_boundary"]["kernel_denials"]!=20
                or r["file_boundary"]["file_hook_denials"]!=40
                or r["process_boundary"]["external_signal_denied"] is not True
                or r["process_boundary"]["mach_task_port_denied"] is not True):
            raise ValueError("Existing commissioning evidence differs")
        model=replace(baseline.review_policy.model,max_prompt_bytes=65536)
        for cid,criterion in contract["criteria"]:
            if cid in contract["semantic_map"]:
                prepare_inspection(model,criterion,(workspace/"VERIFICATION.md").read_bytes())
        deployment={"db":baseline.db,"workspace":str(workspace),
            "archive_root":baseline.submission.archive_root,"log_root":baseline.log_root,
            "receipt_root":baseline.receipt_root,"good_root":baseline.good_root,
            "limits":asdict(limits),"model":asdict(model),
            "principal":baseline.review_policy.principal}
        credential={"schema":"penny.browser-reviewer/v1","task_id":TASK,
            "link":{"host":"192.168.50.50","identity":str(browser/"identity"),
                    "known_hosts":str(browser/"known_hosts")}}
        commissioning={"schema":"penny.browser-commissioning/v1",
            "authority":"owner-approved-physical-and-role-isolation","task_id":TASK,
            "credential_sha256":sha256(canonical_bytes(credential)).hexdigest(),
            "runtime_revision":REV,"browser":d["browser"],
            "identity_sha256":sha256(private_input(browser/"identity",65536)).hexdigest(),
            "known_hosts_sha256":sha256(private_input(browser/"known_hosts",65536)).hexdigest(),
            "diagnostic_sha256":sha256(diagnostic).hexdigest(),
            "host_isolation_sha256":sha256(host).hexdigest(),
            "reviewer_isolation_sha256":sha256(reviewer).hexdigest()}
        work=Path(mkdtemp(prefix="penny-calculator-activation.",dir=home))
        (work/"stage").mkdir(mode=0o700)
        report=stage_candidate(stage=work/"stage",root=home/".penny-native",home=home,
            deployment=deployment,contract=contract,credential=credential,
            commissioning=commissioning,diagnostic=diagnostic,
            host_isolation=host,reviewer_isolation=reviewer)
        print("=== POLICY CANDIDATE STAGED ===")
        print(json.dumps(report,indent=2))
        with closing(sqlite3.connect(Path(baseline.db).as_uri()+"?mode=ro",uri=True)) as conn:
            conn.row_factory=sqlite3.Row
            task=kb.get_task(conn,TASK)
            print("Task status:",task.status)
            print("Assignee:",task.assignee)
            print("Native resume phase:",kb._resume_status_from_events(conn,TASK))
        print("Activation directory:",work)
        print("Production remains held; owner approval of scoped evidence required.")
        return 0
    except Exception:
        logger.exception("Calculator activation staging stopped")
        return 1


if __name__=="__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
