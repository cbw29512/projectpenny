"""Run the existing calculator Node suite using the installed Glassbox backend.

The trusted QC caller supplies archived bytes. A fresh subprocess selects the
already installed Penny sandbox profile and a disposable workspace, not the
live product directory. No model call, package install or scheduler mutation.
"""
from contextlib import closing
from hashlib import sha256
import json
import logging
import os
from pathlib import Path
import shlex
import sqlite3
import sys
from tempfile import TemporaryDirectory
from uuid import uuid4

from .calculator_suite import NODE_RELATIVE, MAX_OUTPUT, verify_suite, classify_output
from .common import canonical_bytes
from .ollama_transport import strict_json
from penny.runtime.research_pipe import exchange_pipe, SAFE_ERRORS

logger = logging.getLogger(__name__)
TASK = "t_195fa06f"
MAX_HTML = 256*1024
SIGNAL_RULES = "(deny signal)\n(allow signal (target self))\n(allow signal (target children))"


def child_environment(home):
    """Fresh local profile bootstrap, not the live managed worker environment."""
    return {"HOME":str(home), "PATH":"/usr/bin:/bin:/usr/sbin:/sbin",
            "HERMES_HOME":str(home/".hermes/profiles/penny"),
            "HERMES_PROFILE":"penny", "LANG":"en_US.UTF-8"}


def execute_suite(artifacts, *, held_probe=False):
    """Run only the pinned regression suite against immutable candidate HTML."""
    try:
        if sys.platform != "darwin":
            raise ValueError("Installed MacBook Node executor required")
        html, tests = artifacts["index.html"], artifacts["test.js"]
        verify_suite(tests)
        if type(html) is not bytes or not 0<len(html)<=MAX_HTML:
            raise ValueError("Invalid archived HTML size")
        home=Path.home().resolve(strict=True)
        live=home/".hermes/hermes-agent"
        source=Path(__file__).resolve().parents[2]
        with TemporaryDirectory(prefix="penny-node-review-",dir=home) as folder:
            scratch=Path(folder)
            for name,raw in (("index.html",html),("test.js",tests)):
                (scratch/name).write_bytes(raw)
            code=("import sys;sys.path[:0]=sys.argv[1:3];"
                  "from penny.qc.calculator_suite_execution import child;"
                  "raise SystemExit(child())")
            reply=exchange_pipe([sys.executable,"-I","-B","-c",code,str(source),
                str(live),str(scratch),sha256(html).hexdigest(),
                "held-probe" if held_probe else "native"],b"run",
                max_response_bytes=MAX_OUTPUT*3,timeout=100,env=child_environment(home))
            if any((scratch/name).read_bytes()!=raw for name,raw in
                   (("index.html",html),("test.js",tests))):
                raise ValueError("Regression input changed during execution")
            row=strict_json(reply)
            if set(row)!={"output","exit_code"}:
                raise ValueError("Invalid bounded Node execution response")
            return {"output":row["output"],**classify_output(row["output"],row["exit_code"])}
    except Exception as exc:
        logger.warning("Calculator sandbox execution refused (%s)",type(exc).__name__)
        raise


def child():
    """Trusted subprocess; use the same actual launch policy as owner preflight."""
    env=None
    stage="frame"
    try:
        if sys.platform!="darwin" or sys.stdin.buffer.read(4)!=b"run":
            raise ValueError("Invalid owner execution frame")
        mode=sys.argv[5]
        if mode not in ("native","held-probe"):
            raise ValueError("Unknown execution mode")
        stage="input"
        home=Path.home().resolve(strict=True)
        scratch=Path(sys.argv[3])
        if (scratch.parent!=home or not scratch.name.startswith("penny-node-review-")
                or scratch.resolve(strict=True)!=scratch):
            raise ValueError("Unexpected disposable regression workspace")
        if sha256((scratch/"index.html").read_bytes()).hexdigest()!=sys.argv[4]:
            raise ValueError("Disposable HTML identity differs")
        verify_suite((scratch/"test.js").read_bytes())
        os.environ["HERMES_HOME"]=str(home/".hermes/profiles/penny")
        stage="imports"
        from hermes_cli import kanban_db as kb
        from hermes_cli.config import load_config_readonly
        from hermes_cli.plugins import discover_plugins
        from gateway.session_kanban import kanban_launch_policy
        from gateway.session_policy import policy_scope
        from tools.file_tools import _get_file_ops
        from tools.terminal_tool import _get_env_config
        stage="task"
        db=home/".hermes/kanban/boards/penny-business/kanban.db"
        product=home/"Penny/products/profit-calculator"
        with closing(sqlite3.connect(db.as_uri()+"?mode=ro",uri=True)) as conn:
            conn.row_factory=sqlite3.Row
            task=kb.get_task(conn,TASK)
            if task is None or task.workspace_path!=str(product):
                raise ValueError("Unexpected calculator workspace")
            state=(task.status,task.assignee)
            if mode=="held-probe":
                if (state not in (("blocked","penny"),("blocked","qc"))
                        or task.current_run_id is not None or task.claim_lock
                        or conn.execute("SELECT 1 FROM tasks WHERE status IN (\'ready\',\'review\',\'running\') LIMIT 1").fetchone()):
                    raise ValueError("Expected idle held calculator for probe")
            elif state not in (("blocked","penny"),("running","qc")):
                raise ValueError("Calculator is not held or in independent review")
        stage="node"
        node=home/NODE_RELATIVE
        if not node.is_file() or not os.access(node,os.X_OK):
            raise ValueError("Previously verified Hermes Node unavailable")
        stage="launch"
        os.chdir(home/".hermes/hermes-agent")
        launch=kanban_launch_policy(task,str(scratch),load_config_readonly())
        os.chdir(scratch)
        stage="scope"
        with policy_scope(launch,home=os.environ["HERMES_HOME"]):
            discover_plugins()
            stage="backend"
            config=_get_env_config()
            if config["env_type"]!="glassbox" or config["cwd"]!=str(scratch):
                raise ValueError("Disposable Glassbox workspace unavailable")
            stage="confinement"
            env=_get_file_ops("native-calculator-suite-"+uuid4().hex).env
            if (getattr(env,"uses_host_filesystem",True) or Path(env.workspace)!=scratch
                    or env.policy.network or SIGNAL_RULES not in env.profile_path.read_text()):
                raise ValueError("Regression execution confinement unavailable")
            # Verify the disposable sandbox cannot open the live candidate.
            # The approved suite must read only its own immutable copy.
            stage="denial"
            denial=env.execute("exec 3<"+shlex.quote(str(product/"index.html")),timeout=10)
            if (type(denial.get("returncode")) is not int or denial["returncode"]==0
                    or not any(x in denial.get("output","") for x in
                               ("Operation not permitted","Permission denied"))):
                raise ValueError("Live product is accessible from disposable sandbox")
            command="cd "+shlex.quote(str(scratch))+" && /usr/bin/env -i PATH=/usr/bin:/bin HOME="+shlex.quote(str(scratch))+" TMPDIR="+shlex.quote(str(scratch))+" "+shlex.quote(str(node))+" test.js"
            stage="suite"
            row=env.execute(command,timeout=60)
            output=row.get("output")
            classify_output(output,row.get("returncode"))
        stage="cleanup"
        env.cleanup()
        env=None
        stage="response"
        sys.stdout.buffer.write(canonical_bytes({"output":output,"exit_code":row["returncode"]}))
        return 0
    except Exception as exc:
        # stderr is a fixed vocabulary; no inherited secret or arbitrary error text.
        category=type(exc).__name__
        if category not in SAFE_ERRORS:
            category="RuntimeError"
        print(f"Calculator Node stage {stage} refused ({category})",file=sys.stderr)
        return 1
    finally:
        if env is not None:
            try:
                env.cleanup()
            except Exception:
                logger.exception("Calculator Node sandbox cleanup failed")
