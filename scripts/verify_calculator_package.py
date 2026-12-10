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
import sqlite3
import sys

logger = logging.getLogger(__name__)
TASK = "t_195fa06f"
REV = "604fb91c3e69ce08c17d2a49d7ce1f0b669ed9ae"
BROWSER = "Chrome/159.0.8154.58"
ORIGINAL_HTML = "59808423d6657aec3c74d450cde57c41e6689238f64f5ca51b2762bff592ac8a"


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence",required=True,type=Path)
    args=parser.parse_args()
    try:
        if sys.platform!="darwin":
            raise ValueError("MacBook owner only")
        os.umask(0o077)
        home=Path.home().resolve(strict=True)
        live=home/".hermes/hermes-agent"
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
        sys.path.insert(1,str(live))
        from penny.qc.calculator_suite import PATHS,verify_suite
        from penny.qc.calculator_suite_execution import execute_suite
        from penny.qc.common import ValidationLimits,canonical_bytes
        from penny.qc.private_record import open_private_root
        from penny.qc.workspace_capture import snapshot_workspace
        from penny.qc.browser_ssh import parse_browser_link,open_browser_runner
        from penny.qc.calculator_package_observation import inspect_browser_package
        from hermes_cli import kanban_db as kb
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
        # Use the exact same runner the independent native QC worker will use.
        node_report=execute_suite(captured)
        with (args.evidence/"node-output.txt").open("x") as stream:
            stream.write(node_report["output"])
        print(node_report["output"],flush=True)
        node_report={k:v for k,v in node_report.items() if k!="output"}
        if snapshot_workspace(str(workspace),PATHS,limits=limits)!=captured:
            raise ValueError("Original product package changed during Node test")
        print("Node suite:",node_report["status"],flush=True)
        link=home/".penny-browser-link"
        cfg=parse_browser_link({"host":"192.168.50.50","identity":str(link/"identity"),
            "known_hosts":str(link/"known_hosts")},protected_paths=(workspace,args.evidence,home/".penny-native"))
        run=open_browser_runner(cfg,protected_paths=(workspace,args.evidence,home/".penny-native"),
                                runtime_revision=REV)
        def persist(mode,raw,comparison):
            with (args.evidence/(mode+".json")).open("xb") as stream:
                stream.write(raw)
            print(mode,comparison["status"],flush=True)
            if comparison["status"]!="passed":
                print(json.dumps(comparison,sort_keys=True),flush=True)
        reports=inspect_browser_package(captured["index.html"],runner=run,
                    revision=REV,browser=BROWSER,persist=persist)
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

if __name__=="__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
