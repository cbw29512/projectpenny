"""Validate actual installed service identities and review aggregate readback."""
import argparse
import json
import logging
from pathlib import Path
import subprocess
import sys
from time import time, sleep
from urllib.request import build_opener, ProxyHandler

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from penny.qc.review_metrics_transport import validate_review_metrics
from mac_observer_identity import running_pid

logger = logging.getLogger(__name__)
BASE = "http://127.0.0.1:8788"


def output(*args):
    return subprocess.check_output(args, text=True, timeout=8).strip()


def service_pid(unit, *, user=False):
    prefix = ["systemctl"]+(["--user"] if user else [])
    subprocess.run([*prefix,"is-active","--quiet",unit],check=True,timeout=5)
    pid = int(output(*prefix,"show",unit,"-p","MainPID","--value"))
    if pid<=0:
        raise ValueError("Service process unavailable")
    return pid


def pid_for(mode, root):
    if mode=="mac":
        return running_pid(output("sudo","-n","launchctl","print","system/com.penny.animation-observer"))
    pid=service_pid("penny-command-center.service",user=True)
    proc=Path("/proc")/str(pid)
    cwd=(proc/"cwd").resolve(strict=True)
    args=(proc/"cmdline").read_bytes().split(b"\0")
    if not any((cwd/Path(arg.decode())).resolve()==root/"studio/server.py"
               for arg in args[1:] if arg and not arg.startswith(b"-")):
        raise ValueError("Unexpected dashboard process")
    return pid


def display():
    pid=service_pid("penny-animation-kiosk.service")
    args=(Path("/proc")/str(pid)/"cmdline").read_bytes().split(b"\0")
    if (Path(args[0].decode()).name!="cage" or b"--kiosk" not in args
            or b"/snap/bin/chromium" not in args or (BASE+"/").encode() not in args):
        raise ValueError("Unexpected kiosk process")
    return pid


def verified(row):
    result=validate_review_metrics(row,int(time()))
    if result is None:
        raise ValueError("Product review feed missing, stale or invalid")
    return result


def preflight_once():
    path=Path("/srv/nas/AnimationStudio/logs/mac-production.json")
    # A bounded read of the existing atomic observer snapshot only.
    with path.open("rb") as stream:
        raw=stream.read(1024*1024+1)
    if len(raw)>1024*1024:
        raise ValueError("Oversized observer snapshot")
    data=json.loads(raw)
    observed=data.get("observed_at")
    if type(observed) not in (int,float) or not -2<=time()-observed<=30:
        raise ValueError("Mac observer snapshot stale")
    print(json.dumps(verified(data.get("product_review_metrics"))))


def preflight():
    # The existing observer may still be in its first bounded native read.
    # Retry the atomic snapshot rather than assuming publication after 6s.
    for attempt in range(15):
        try:
            preflight_once()
            return
        except Exception as exc:
            logger.warning("Review publication not ready (%s)",type(exc).__name__)
            if attempt==14:
                raise
            sleep(1)


def read_api(work):
    opener=build_opener(ProxyHandler({}))
    for attempt in range(8):
        try:
            with opener.open(BASE+"/api/status",timeout=5) as response:
                raw=response.read(2*1024*1024+1)
            if len(raw)>2*1024*1024:
                raise ValueError("Oversized status")
            data=json.loads(raw)
            metrics=data["company_metrics"]
            if data["operations"]["schema"]!=1 or "services" not in data["operations"]:
                raise ValueError("Existing operations feed missing")
            if metrics["qualification"]["correct"]!=100:
                raise ValueError("Existing QC exam missing")
            row=verified(metrics["product_reviews"])
            # Read back the exact newly installed asset.
            with opener.open(BASE+"/app.js",timeout=5) as response:
                if response.read(1024*1024+1)!=(work/"stage/web/app.js").read_bytes():
                    raise ValueError("Unexpected served asset")
            (work/"review-readback.json").write_text(json.dumps(row))
            print(json.dumps(row,indent=2))
            return
        except Exception as exc:
            logger.warning("Review API readback unavailable (%s)",type(exc).__name__)
            if attempt==7:
                raise
            sleep(1)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("pid","display","preflight","api"))
    parser.add_argument("args",nargs="*")
    args=parser.parse_args()
    try:
        if args.action=="pid":
            mode,root=args.args
            print(pid_for(mode,Path(root).resolve(strict=True)))
        elif args.action=="display":
            print(display())
        elif args.action=="preflight":
            preflight()
            display()
        else:
            read_api(Path(args.args[0]))
        return 0
    except Exception as exc:
        logger.error("Review telemetry verification refused (%s): %s",type(exc).__name__,exc)
        return 1


if __name__=="__main__":
    raise SystemExit(main())
