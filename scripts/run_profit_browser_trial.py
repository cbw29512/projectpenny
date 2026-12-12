"""Run the observed calculator through a private isolated browser trial.

This is limited physical diagnostic evidence, not a commissioned untrusted
artifact sandbox, native QC receipt or permission to release a card.
"""
import argparse
import base64
from hashlib import sha256
import json
import logging
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from penny.qc.profit_browser_cases import specifications,compare_observations
from penny.qc.browser_layout_comparison import compare_layout as compare_browser_layout

logger=logging.getLogger(__name__)
MAX_BYTES=256*1024


def compare_layout(rows):
    """Keep the calculator diagnostic interface; use the shared QC comparator."""
    return compare_browser_layout(rows,specifications()[0])


def trial(path,expected,node,host_netns,*,mode="functional"):
    try:
        if sys.platform!="linux" or os.getuid()==0:
            raise ValueError("Nonroot Linux process required")
        if os.readlink("/proc/self/ns/net")==host_netns or any(
                name!="lo" for _,name in socket.if_nameindex()):
            raise ValueError("Isolated network namespace required")
        if path.resolve(strict=True)!=path or not path.is_file() or path.stat().st_size>MAX_BYTES:
            raise ValueError("Canonical bounded candidate copy required")
        raw=path.read_bytes()
        if not raw or len(raw)>MAX_BYTES or sha256(raw).hexdigest()!=expected:
            raise ValueError("Exact candidate hash differs")
        if mode not in ("functional","layout"):
            raise ValueError("Unknown browser trial mode")
        cases=specifications()
        request=json.dumps({"html":base64.b64encode(raw).decode("ascii"),
            "sha256":expected,"host_netns":host_netns,"mode":mode,
            "cases":cases[:1] if mode=="layout" else cases})
        proc=subprocess.Popen([str(node),str(ROOT/"scripts/browser_qc_run.mjs")],
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,start_new_session=True)
        try:
            output,_=proc.communicate(request,timeout=180)
        except BaseException:
            os.killpg(proc.pid,signal.SIGKILL)
            proc.wait()
            raise
        if proc.returncode or len(output.encode())>MAX_BYTES:
            raise RuntimeError("Browser trial failed or exceeded output limit")
        result=json.loads(output)
        if (result.get("schema")!="penny.browser-trial/v1" or result.get("sha256")!=expected
                or result.get("network_namespace_verified") is not True or result.get("mode")!=mode):
            raise ValueError("Browser trial identity mismatch")
        # Report actual DOM observations separately from the pure comparison.
        comparison=(compare_layout(result["rows"]) if mode=="layout" else compare_observations(result["rows"]))
        return {"schema":"penny.profit-browser-trial/v1","browser":result["browser"],
            "artifact_sha256":expected,"network_namespace_verified":True,"mode":mode,
            "observations":result["rows"],"comparison":comparison,
            "physical_browser_trial":True,"native_review_receipt":False,
            "untrusted_product_isolation_verified":False,"product_accepted":False}
    except Exception:
        logger.exception("Calculator browser trial stopped")
        raise


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--html",type=Path,required=True)
    p.add_argument("--sha256",required=True)
    p.add_argument("--node",type=Path,required=True)
    p.add_argument("--host-netns",required=True)
    p.add_argument("--layout-only",action="store_true")
    args=p.parse_args()
    try:
        result=trial(args.html,args.sha256,args.node,args.host_netns,
                     mode="layout" if args.layout_only else "functional")
        print(json.dumps(result,indent=2))
        return 0 if result["comparison"]["status"]=="passed" else 2
    except Exception:
        return 1


if __name__=="__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
