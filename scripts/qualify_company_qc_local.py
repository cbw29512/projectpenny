#!/usr/bin/env python3
"""Target QC qualification over MacBook-initiated local SSH forwarding."""
import argparse
from hashlib import sha256
from io import BytesIO
import json
import logging
from pathlib import Path
import secrets
import shlex
import subprocess
import sys
from threading import Thread
from time import monotonic,sleep
from zipfile import ZipFile,ZIP_DEFLATED

from qualify_company_qc_tunnel import ROOT,bundle_bytes
from company_qc_live import live_config, build_live_server, CRITERION
from penny.qc.adapter_config import AdapterConfig
from company_qc_tunnel_fixture import build_server
from company_tunnel_diagnostics import failure_code

logger = logging.getLogger(__name__)
QC_PORT = 18883
BOOTSTRAP = """
import json,pathlib,sys,tempfile,zipfile
if sys.platform != 'darwin' or sys.version_info < (3,10):
    raise SystemExit('Expected MacBook Python 3.10+')
raw=sys.stdin.buffer.read(2*1024*1024+1)
if not 0<len(raw)<=2*1024*1024:
    raise SystemExit('Invalid fixture bundle')
with tempfile.TemporaryDirectory(prefix='penny-qc-local-') as directory:
    bundle=pathlib.Path(directory)/'fixture.zip'
    bundle.write_bytes(raw)
    with zipfile.ZipFile(bundle) as z:
        cfg=json.loads(z.read('local.json'))
    sys.path.insert(0,str(bundle))
    from company_qc_tunnel_fixture import inspect_client
    from company_local_forward import inspect_over_local_forward
    from penny.qc.adapter_config import AdapterConfig
    from functools import partial
    try:
        client=inspect_client if cfg.get('adapter') is None else partial(inspect_client,\n            config=AdapterConfig(**cfg['adapter']),criterion=cfg['criterion'])
        result=inspect_over_local_forward(cfg,client)
    except Exception as exc:
        print('local-qualification-failed:'+type(exc).__name__,file=sys.stderr)
        raise SystemExit(3)
    print(json.dumps(result,sort_keys=True))
"""


def local_bundle(config):
    out=BytesIO()
    with ZipFile(BytesIO(bundle_bytes(0,config["token"],
                 config["artifact"].encode("ascii")))) as source:
        with ZipFile(out,"w",compression=ZIP_DEFLATED) as target:
            for name in source.namelist():
                target.writestr(name,source.read(name))
            target.write(ROOT/"scripts"/"company_local_forward.py","company_local_forward.py")
            target.write(ROOT/"penny"/"qc"/"local_forward.py","penny/qc/local_forward.py")
            target.writestr("local.json",json.dumps(config))
    return out.getvalue()


def qualify(args):
    server=thread=None
    try:
        token=secrets.token_hex(32)
        artifact="synthetic-"+secrets.token_hex(32)
        # Preserve the real loopback proxy and bind the exact allowed port.
        adapter=live_config(args.live_model) if args.live_model else None
        if adapter is None:
            server,calls=build_server(token,artifact.encode("ascii"),port=QC_PORT)
        else:
            artifact="Export: downloads the current puzzle as a printable PDF. Reference: "+artifact
            server,calls=build_live_server(token,AdapterConfig(**adapter),QC_PORT)
        thread=Thread(target=server.serve_forever,kwargs={"poll_interval":0.1},daemon=True)
        thread.start()
        config={"host":args.qc_host,"user":"penny-qc-link","key":args.qc_identity,
            "known":args.qc_known_hosts,"qc_port":QC_PORT,"token":token,"artifact":artifact,
            "adapter":adapter,"criterion":CRITERION}
        cmd=["ssh","-T","-F","/dev/null","-i",str(Path(args.identity).expanduser()),
            "-o","BatchMode=yes","-o","IdentitiesOnly=yes","-o","StrictHostKeyChecking=yes",
            "-o","ConnectTimeout=5","-o","ClearAllForwardings=yes","-o","ForwardAgent=no",
            "-o","ForwardX11=no","-o","UpdateHostKeys=no",f"{args.user}@{args.host}",
            shlex.quote(args.mac_python)+" -I -B -c "+shlex.quote(BOOTSTRAP)]
        sleep(3)
        start=monotonic()
        result=subprocess.run(cmd,input=local_bundle(config),capture_output=True,
                              timeout=180 if adapter is not None else 45,check=False)
        if result.returncode:
            category=("mac-local-forward-or-client-failed" if result.returncode==3
                      else failure_code(result.returncode,result.stderr))
            logger.error("Target diagnostic: %s",category)
            raise RuntimeError("Local tunnel qualification failed")
        if len(result.stdout)>4096:
            raise ValueError("Oversized target result")
        row=json.loads(result.stdout)
        expected={"schema":"penny.qc-tunnel-fixture/v1",
            "artifact_sha256":sha256(artifact.encode("ascii")).hexdigest(),
            "unauthorized_rejected":True,"synthetic":True,"production_authorized":False}
        if row!=expected or calls!=["/api/chat"]:
            raise ValueError("Cross-host synthetic evidence differs")
        return {**row,"status":"passed","direction":"mac-to-nucbox-local",
                "round_trip_ms":round((monotonic()-start)*1000),
                "actual_model_inference":adapter is not None,"model_config":adapter}
    except Exception as exc:
        logger.error("Local QC qualification stopped (%s)",type(exc).__name__)
        raise
    finally:
        if thread is not None:
            server.shutdown()
            thread.join(2)
        if server is not None:
            server.server_close()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("host","user","identity","mac-python","qc-host","qc-identity","qc-known-hosts"):
        p.add_argument("--"+name,required=True)
    p.add_argument("--live-model",help="Explicit already-resident model; diagnostic only")
    args=p.parse_args()
    try:
        if sys.platform!="linux":
            raise ValueError("Run on NucBox")
        # All addresses and paths are explicit owner-side diagnostic inputs.
        from ipaddress import IPv4Address
        IPv4Address(args.host)
        IPv4Address(args.qc_host)
        if args.user!="chriswilson" or not Path(args.mac_python).is_absolute():
            raise ValueError("Unexpected MacBook operator")
        print(json.dumps(qualify(args),sort_keys=True))
        return 0
    except Exception as exc:
        logger.error("Target qualification not passed (%s)",type(exc).__name__)
        return 1


if __name__=="__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
