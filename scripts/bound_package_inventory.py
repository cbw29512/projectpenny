"""Exact company runtime inventory shared by staging and installation."""
import logging
from pathlib import Path
import re
import subprocess

logger = logging.getLogger(__name__)
COMPANY = frozenset(("bound_company","bound_proposal_inputs","bound_proposal_policy",
    "bound_proposal_worker","bound_proposal_gateway","company_knowledge",
    "company_recovery","decision_archive","decision_learning","native_decision",
    "native_decision_history","native_proposal","native_proposal_history",
    "proposal_evidence","proposal_event_history","proposal_handoff","proposal_qc_receipt",
    "proposal_source_review","bound_proposal_review","public_source_capture","proposal_capture","bound_learning",
    "research_capture","research_exchange","research_inference","research_pipe",
    "research_prompt","research_route","research_ssh","research_wire"))


def package_paths(repo,revision):
    try:
        if not re.fullmatch(r"[a-f0-9]{40}",revision):
            raise ValueError("Exact source revision required")
        raw=subprocess.check_output(["git","-C",str(repo),"ls-tree","-r",
            "--name-only",revision,"--","penny/qc","penny/runtime"]).decode().splitlines()
        qc=[p for p in raw if p.startswith("penny/qc/")]
        if not qc or any(not re.fullmatch(r"penny/qc/[A-Za-z0-9_]+\.py",p) for p in qc):
            raise ValueError("Unexpected qualified QC inventory")
        company={f"penny/runtime/{name}.py" for name in COMPANY}
        if not company.issubset(raw):
            raise ValueError("Integrated company package is incomplete")
        return sorted(set(qc)|company)
    except Exception as exc:
        logger.warning("Integrated package inventory refused (%s)",type(exc).__name__)
        raise


def verify_probe_revision(probe,revision):
    try:
        marker=Path(probe)/"penny-revision"
        if marker.resolve(strict=True)!=marker or not marker.is_file():
            raise ValueError("Unsafe disposable source revision marker")
        if marker.stat().st_size!=41 or marker.read_bytes()!=revision.encode("ascii")+b"\n":
            raise ValueError("Disposable probe used a different Penny revision")
    except Exception as exc:
        logger.warning("Disposable revision mismatch (%s)",type(exc).__name__)
        raise
