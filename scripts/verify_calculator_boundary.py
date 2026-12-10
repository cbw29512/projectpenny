"""Owner preflight against the real held calculator and installed sandbox.

Reuse qualified native file, hook and process probes. No model invocation,
artifact edits, policy installation, or production release.
"""
import argparse
from contextlib import closing
from hashlib import sha256
import json
import logging
import os
from pathlib import Path
import sqlite3
import sys
from uuid import uuid4

logger = logging.getLogger(__name__)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence",type=Path,required=True)
    args = parser.parse_args()
    env = None
    try:
        if sys.platform != "darwin":
            raise ValueError("MacBook owner preflight only")
        os.umask(0o077)
        home = Path.home().resolve(strict=True)
        live = home / ".hermes/hermes-agent"
        os.environ["HERMES_HOME"] = str(home / ".hermes/profiles/penny")
        sys.path.insert(0,str(live))
        from hermes_cli import kanban_db as kb
        from hermes_cli.config import load_config_readonly
        from hermes_cli.plugins import discover_plugins, invoke_hook
        from gateway.session_kanban import kanban_launch_policy
        from gateway.session_policy import policy_scope
        from tools.terminal_tool import _get_env_config
        from tools.file_tools import (_get_file_ops, read_file_tool,
                                      write_file_tool, search_tool, patch_tool)
        from penny.qc.bound_runtime_policy import load_policy
        from penny.qc.private_record import open_private_root
        from verify_p01_native_boundary import probe, protected_roots
        from verify_p01_process_boundary import profile_for, verify, RULES
        from reconcile_calculator_workspace import TASK, RELATIVE
        baseline = load_policy("t_15b3dc44")
        workspace = home / "Penny" / RELATIVE
        if workspace.resolve(strict=True) != workspace or not (workspace/"index.html").is_file():
            raise ValueError("Actual calculator artifact directory unavailable")
        with closing(sqlite3.connect(Path(baseline.db).as_uri()+"?mode=ro",uri=True)) as conn:
            conn.row_factory = sqlite3.Row
            task = kb.get_task(conn,TASK)
            if (task is None or task.status != "blocked" or task.assignee != "penny"
                    or task.current_run_id is not None or task.workspace_path != str(workspace)):
                raise ValueError("Calculator card must be held and reconciled to product directory")
            if conn.execute("SELECT 1 FROM tasks WHERE status IN ('ready','review','running') LIMIT 1").fetchone():
                raise ValueError("Another business task is active")
        reviewer = home / ".penny-browser-reviewer"
        reviewer.mkdir(mode=0o700,exist_ok=True)
        browser = home / ".penny-browser-link"
        for root in (reviewer,browser,args.evidence):
            os.close(open_private_root(root))
        protected = list(dict.fromkeys([*protected_roots(home,baseline),reviewer,browser]))
        if any(root.is_relative_to(workspace) or workspace.is_relative_to(root)
               for root in protected):
            raise ValueError("Protected root overlaps product workspace")
        os.chdir(live)
        launch = kanban_launch_policy(task,str(workspace),load_config_readonly())
        os.chdir(workspace)
        with policy_scope(launch,home=os.environ["HERMES_HOME"]):
            discover_plugins()
            config = _get_env_config()
            if config["env_type"] != "glassbox" or config["cwd"] != str(workspace):
                raise ValueError("Wrong native calculator launch backend")
            probe_id = "owner-calculator-" + uuid4().hex
            env = _get_file_ops(probe_id).env
            if (getattr(env,"uses_host_filesystem",True) or Path(env.workspace)!=workspace
                    or env.policy.network):
                raise ValueError("Native file tool confinement unavailable")
            result = probe(env,workspace,protected,probe_id,read=read_file_tool,
                           write=write_file_tool,search=search_tool,patch=patch_tool,hook=invoke_hook)
            profile_hash = sha256(env.profile_path.read_bytes()).hexdigest()
        profile = profile_for(home,workspace)
        if RULES not in profile:
            raise ValueError("Installed process signal confinement missing")
        process = verify(profile,workspace)
        report = {"schema":"penny.calculator-boundary/v1","task_id":TASK,
                  "file_boundary":result,"process_boundary":process,
                  "native_profile_sha256":profile_hash,
                  "installed_policy_verified":True,"live_dispatched_worker_verified":False,
                  "production_authorized":False}
        with (args.evidence/"reviewer-boundary.json").open("x") as stream:
            json.dump(report,stream,sort_keys=True)
        print(json.dumps(report,sort_keys=True))
        return 0
    except Exception as exc:
        logger.error("Calculator boundary stopped: %s",str(exc)[:400])
        return 1
    finally:
        if env is not None:
            try:
                env.cleanup()
            except Exception:
                logger.exception("Calculator sandbox cleanup failed")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
