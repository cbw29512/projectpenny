"""Exact existing calculator regression suite identity and result parser.

The approved suite is not a general executable allowlist. The caller must
establish isolation and independently execute the immutable candidate bytes.
"""
from hashlib import sha256
import logging
import re

logger = logging.getLogger(__name__)
SUITE_SHA256 = "aa7433c056c1e627d90489407cff3267057eb3b8515bfcb983b87d090338a7a0"
NODE_RELATIVE = ".hermes/tools/node-26.12.1-darwin-arm64/bin/node"
PATHS = frozenset({"index.html","test.js","VERIFICATION.md"})
CASES = (
    "Standard calculation", "Fixed fee only", "High volume calculation",
    "Zero revenue", "Negative price", "Fractional transactions",
    "Transactions exceed units", "Units sold with zero transactions",
    "String inputs from the DOM", "Empty price", "Empty units",
    "Platform fee above 100%", "100% fee boundary", "Negative units",
    "Negative fixed fee", "Negative expenses", "Fractional units",
    "Net loss reports negative margin",
)
MAX_OUTPUT = 65536


def verify_suite(raw):
    """Preserve the owner-observed test suite; never accept a replacement."""
    try:
        if type(raw) is not bytes or sha256(raw).hexdigest()!=SUITE_SHA256:
            raise ValueError("Existing calculator test suite identity differs")
        return SUITE_SHA256
    except Exception as exc:
        logger.warning("Calculator regression suite refused (%s)",type(exc).__name__)
        raise


def classify_output(output, exit_code):
    """Only the exact observed 18 named controls plus matching summary pass.

    Unexpected output is not a verified product failure. A complete nonzero
    summary with explicit failed test names records an actual failed suite.
    """
    try:
        if type(output) is not str or len(output.encode("utf-8"))>MAX_OUTPUT:
            raise ValueError("Unexpected regression output size")
        if type(exit_code) is not int:
            raise ValueError("Missing regression exit status")
        lines=[line.strip() for line in output.splitlines() if line.strip()]
        summary=[re.fullmatch(r"(\d+) passed, (\d+) failed",line) for line in lines]
        summary=[m for m in summary if m is not None]
        passed=[line[6:] for line in lines if line.startswith("PASS: ")]
        failed=[line[6:] for line in lines if line.startswith("FAIL: ")]
        if (len(summary)!=1 or len(passed)!=len(set(passed))
                or not set(passed).issubset(CASES)):
            raise ValueError("Regression output does not identify exact suite")
        p,f=map(int,summary[0].groups())
        if p!=len(passed) or p+f!=len(CASES):
            raise ValueError("Regression summary differs from observed cases")
        if f==0 and tuple(passed)==CASES and not failed and exit_code==0:
            status="passed"
            names=[]
        elif f>0 and exit_code!=0 and len(failed)==f:
            # The existing suite may append failure reasons after the name.
            missing=set(CASES)-set(passed)
            names=[]
            for line in failed:
                matches=[name for name in missing if line==name or
                         line.startswith(name+":") or line.startswith(name+" - ")]
                if len(matches)!=1:
                    raise ValueError("Failed suite case identity unavailable")
                names.append(matches[0])
            if len(set(names))!=f:
                raise ValueError("Duplicate failed suite case")
            status="failed"
        else:
            raise ValueError("Regression result is incomplete or inconsistent")
        return {"schema":"penny.calculator-node-suite/v1","status":status,
                "passed":p,"failed":f,"exit_code":exit_code,
                "case_names":list(CASES),"failed_case_names":names,
                "output_sha256":sha256(output.encode()).hexdigest()}
    except Exception as exc:
        logger.warning("Calculator regression output refused (%s)",type(exc).__name__)
        raise


def child_environment(home):
    """Fresh local profile bootstrap, not the live managed worker environment."""
    return {"HOME":str(home), "PATH":"/usr/bin:/bin:/usr/sbin:/sbin",
            "HERMES_HOME":str(home/".hermes/profiles/penny"),
            "HERMES_PROFILE":"penny", "LANG":"en_US.UTF-8"}


def verify_execution_task(task, product, mode, conn):
    """Allow an explicit held diagnostic without authorizing acceptance."""
    try:
        if task is None or task.workspace_path != str(product):
            raise ValueError("Unexpected calculator workspace")
        state = (task.status, task.assignee)
        if mode == "held-probe":
            if (state not in (("blocked", "penny"), ("blocked", "qc"))
                    or task.current_run_id is not None or task.claim_lock
                    or conn.execute("SELECT 1 FROM tasks WHERE status IN ('ready','review','running') LIMIT 1").fetchone()):
                raise ValueError("Expected idle held calculator for probe")
        elif mode != "native" or state not in (("blocked", "penny"), ("running", "qc")):
            raise ValueError("Calculator is not held or in independent review")
    except Exception as exc:
        logger.warning("Calculator execution task refused (%s)", type(exc).__name__)
        raise


def installed_review_python(live):
    """Use the committed Hermes venv, not the managed worker's bare launcher.

    PM may attach site-packages in-process to a store interpreter. Isolated
    children do not inherit that sys.path. Resolve the existing selection
    without provisioning, and preserve the venv executable's symlink.
    """
    try:
        from pm.environments import own_state_committed_venv, venv_python
        import os
        environment = own_state_committed_venv(live)
        if environment is None:
            raise ValueError("Committed Hermes dependency environment unavailable")
        python = venv_python(environment)
        if not python.is_absolute() or not python.is_file() or not os.access(python, os.X_OK):
            raise ValueError("Committed Hermes interpreter unavailable")
        return str(python)
    except Exception as exc:
        logger.warning("Calculator review interpreter refused (%s)", type(exc).__name__)
        raise
