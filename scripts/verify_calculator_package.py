"""Owner-run exact existing calculator regression and real browser inspection.

Read the native held task and approved three-file package. Run Node only in
the installed Glassbox backend on a disposable copy, never in the owner shell.
Preserve original bytes and independent evidence; no policy or task mutation.
"""
import argparse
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

logger = logging.getLogger(__name__)
TASK = "t_195fa06f"
REV = "604fb91c3e69ce08c17d2a49d7ce1f0b669ed9ae"
BROWSER = "Chrome/159.0.8154.58"
ORIGINAL_HTML = "59808423d6657aec3c74d450cde57c41e6689238f64f5ca51b2762bff592ac8a"


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence",required=True,type=Path)
    args=parser.parse_args()
    env=None
    try:
        if sys.platform!="darwin":
            raise ValueError("MacBook owner only")
        os.umask(0o077)
        home=Path.home().resolve(strict=True)
        live=home/".hermes/hermes-agent"
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
        sys.path.insert(1,str(live))
        os.environ["HERMES_HOME"]=str(home/".hermes/profiles/penny")
        from penny.qc.calculator_suite import PATHS,NODE_RELATIVE,verify_suite,classify_output
        from penny.qc.common import ValidationLimits,canonical_bytes
        from penny.qc.private_record import open_private_root
        from penny.qc.workspace_capture import snapshot_workspace
        from penny.qc.browser_ssh import parse_browser_link,open_browser_runner
        from penny.qc.profit_browser_cases import compare_observations,specifications
        from penny.qc.browser_layout_comparison import compare_layout
        from hermes_cli import kanban_db as kb
        from hermes_cli.config import load_config_readonly
        from hermes_cli.plugins import discover_plugins
        from gateway.session_kanban import kanban_launch_policy
        from gateway.session_policy import policy_scope
        from tools.file_tools import _get_file_ops
        from tools.terminal_tool import _get_env_config
        os.close(open_private_root(args.evidence))
        workspace=home/"Penny/products/profit-calculator"
        if args.evidence.is_relative_to(workspace) or workspace.is_relative_to(args.evidence):
            raise ValueError("Owner evidence must be outside producer workspace")
        db=home/".hermes/kanban/boards/penny-business/kanban.db"
        with closing(sqlite3.connect(db.as_uri()+"?mode=ro",uri=True)) as conn:
            conn.row_factory=sqlite3.Row
            task=kb.get_task(conn,TASK)
            if (task is None or task.status!="blocked" or task.assignee!="penny"
                    or task.current_run_id is not None or task.claim_lock
                    or task.workspace_path!=str(workspace)):
                raise ValueError("Expected exact idle held calculator card")
            if conn.execute("SELECT 1 FROM tasks WHERE status IN ('ready','review','running') LIMIT 1").fetchone():
                raise ValueError("Another business task is active")
        limits=ValidationLimits(262144,8,262144,524288,32,32,32,32,32,1000,240)
        captured=snapshot_workspace(str(workspace),PATHS,limits=limits)
        if not all(captured.values()):
            raise ValueError("Empty required calculator deliverable")
        verify_suite(captured["test.js"])
        hashes={name:sha256(raw).hexdigest() for name,raw in captured.items()}
        if hashes["index.html"]!=ORIGINAL_HTML:
            raise ValueError("Original held HTML changed; reconcile before owner execution")
        print("Exact existing package:",json.dumps(hashes,sort_keys=True),flush=True)
        node=home/NODE_RELATIVE
        if not node.is_file() or not os.access(node,os.X_OK):
            raise ValueError("Previously verified Hermes Node unavailable")
        os.chdir(live)
        launch=kanban_launch_policy(task,str(workspace),load_config_readonly())
        os.chdir(workspace)
        with policy_scope(launch,home=os.environ["HERMES_HOME"]):
            discover_plugins()
            config=_get_env_config()
            if config["env_type"]!="glassbox" or config["cwd"]!=str(workspace):
                raise ValueError("Actual calculator Glassbox scope unavailable")
            env=_get_file_ops("owner-calculator-suite-"+uuid4().hex).env
            if (getattr(env,"uses_host_filesystem",True) or Path(env.workspace)!=workspace
                    or env.policy.network):
                raise ValueError("Node execution confinement unavailable")
            # A new scratch copy avoids executing tests in the original directory.
            with TemporaryDirectory(prefix="penny-regression-",dir=workspace) as folder:
                scratch=Path(folder)
                for name in ("index.html","test.js"):
                    (scratch/name).write_bytes(captured[name])
                command="cd "+shlex.quote(str(scratch))+" && "+shlex.quote(str(node))+" test.js"
                result=env.execute(command,timeout=60)
                output=result.get("output")
                if type(output) is not str or len(output.encode())>65536:
                    raise ValueError("Missing or oversized Node output")
                with (args.evidence/"node-output.txt").open("x") as stream:
                    stream.write(output)
                print(output,flush=True)
                node_report=classify_output(output,result.get("returncode"))
                for name in ("index.html","test.js"):
                    if (scratch/name).read_bytes()!=captured[name]:
                        raise ValueError("Executed regression copy changed")
        env.cleanup()
        env=None
        if snapshot_workspace(str(workspace),PATHS,limits=limits)!=captured:
            raise ValueError("Original product package changed during Node test")
        print("Node suite:",node_report["status"],flush=True)
        link=home/".penny-browser-link"
        cfg=parse_browser_link({"host":"192.168.50.50","identity":str(link/"identity"),
            "known_hosts":str(link/"known_hosts")},protected_paths=(workspace,args.evidence,home/".penny-native"))
        run=open_browser_runner(cfg,protected_paths=(workspace,args.evidence,home/".penny-native"),
                                runtime_revision=REV)
        reports={}
        for mode in ("functional","layout"):
            trial=run(captured["index.html"],mode=mode)
            if (trial.get("browser")!=BROWSER or trial.get("runtime_revision")!=REV
                    or trial.get("physical_browser_trial") is not True
                    or trial.get("network_namespace_verified") is not True):
                raise ValueError("Unexpected physical browser identity")
            comparison=(compare_observations(trial["observations"]) if mode=="functional"
                        else compare_layout(trial["observations"],specifications()[0]))
            if canonical_bytes(comparison)!=canonical_bytes(trial["comparison"]):
                raise ValueError("Independent browser comparison differs")
            raw=canonical_bytes(trial)
            with (args.evidence/(mode+".json")).open("xb") as stream:
                stream.write(raw)
            reports[mode]={"status":comparison["status"],"evidence_sha256":sha256(raw).hexdigest()}
            print(mode,comparison["status"],flush=True)
            if comparison["status"]!="passed":
                print(json.dumps(comparison,sort_keys=True),flush=True)
        if snapshot_workspace(str(workspace),PATHS,limits=limits)!=captured:
            raise ValueError("Product package changed during browser inspection")
        report={"schema":"penny.calculator-package-observation/v1","task_id":TASK,
                "artifacts":hashes,"node":node_report,"browser":reports,
                "original_bytes_preserved":True,"native_review_receipt":False,
                "production_authorized":False}
        with (args.evidence/"package-observation.json").open("xb") as stream:
            stream.write(canonical_bytes(report))
        print(json.dumps(report,sort_keys=True))
        return 0 if node_report["status"]=="passed" and all(
            row["status"]=="passed" for row in reports.values()) else 2
    except Exception as exc:
        logger.error("Calculator package inspection stopped: %s",str(exc)[:300])
        return 1
    finally:
        if env is not None:
            try:
                env.cleanup()
            except Exception:
                logger.exception("Calculator sandbox cleanup failed")


if __name__=="__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
