#!/usr/bin/env python3
"""Exercise the real QC proxy/client across a disposable SSH reverse tunnel."""
import argparse
from hashlib import sha256
from io import BytesIO
import json
import logging
from pathlib import Path
import re
import secrets
import shlex
import subprocess
import sys
from threading import Thread
from time import monotonic, sleep
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from company_qc_tunnel_fixture import build_server
from company_tunnel_diagnostics import failure_code, FAILURE_CODES

logger = logging.getLogger(__name__)
# The zip contains only checked-out Python modules and a disposable synthetic
# credential/challenge. It is never extracted into the installed Hermes tree.
BOOTSTRAP = """
import json, pathlib, sys, tempfile, zipfile
if sys.platform != 'darwin' or sys.version_info < (3, 10):
    raise SystemExit('Expected MacBook Python 3.10+')
raw = sys.stdin.buffer.read(2*1024*1024+1)
if not 0 < len(raw) <= 2*1024*1024:
    raise SystemExit('Invalid fixture bundle')
with tempfile.TemporaryDirectory(prefix='penny-qc-tunnel-') as directory:
    bundle = pathlib.Path(directory)/'fixture.zip'
    bundle.write_bytes(raw)
    with zipfile.ZipFile(bundle) as z:
        cfg = json.loads(z.read('fixture.json'))
    sys.path.insert(0,str(bundle))
    from company_qc_tunnel_fixture import inspect_client
    print(json.dumps(inspect_client(cfg['port'],cfg['token'],
                                   cfg['artifact'].encode('ascii')),sort_keys=True))
"""


def bundle_bytes(port, token, artifact):
    out = BytesIO()
    with ZipFile(out,"w",compression=ZIP_DEFLATED) as z:
        z.writestr("penny/__init__.py","")
        # Reuse the exact QC client modules from this checked-out revision.
        for name in ("__init__","adapter_config","common","heartbeat",
                     "ollama_transport","remote_client","remote_transport","request","result",
                     "proxy_http","proxy_protocol","proxy_state",
                     "semantic_adapter","semantic_response"):
            path = ROOT/"penny"/"qc"/(name+".py")
            z.write(path,"penny/qc/"+path.name)
        z.write(ROOT/"scripts"/"company_qc_tunnel_fixture.py",
                "company_qc_tunnel_fixture.py")
        z.writestr("fixture.json",json.dumps({"port":port,"token":token,
                                             "artifact":artifact.decode("ascii")}))
    return out.getvalue()


def qualify(host, user, identity, mac_python):
    server = thread = None
    try:
        if (not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9.-]{0,252}",host)
                or not re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_-]{0,63}",user)
                or not Path(mac_python).is_absolute()):
            raise ValueError("Invalid target configuration")
        key = Path(identity).expanduser()
        if not key.is_absolute() or not key.is_file() or key.is_symlink():
            raise ValueError("Existing explicit SSH identity required")
        token = secrets.token_hex(32)
        artifact = ("synthetic-"+secrets.token_hex(32)).encode("ascii")
        server,calls = build_server(token,artifact)
        thread = Thread(target=server.serve_forever,kwargs={"poll_interval":0.1},daemon=True)
        thread.start()
        # Fixed loopback binds only; no new persistent tunnel or known_hosts changes.
        # A random high port collision is an explicit failure, never a fallback.
        remote_port = 49152+secrets.randbelow(16384)
        local_port = server.server_address[1]
        command = ["ssh","-T","-F","/dev/null","-i",str(key),
            "-o","BatchMode=yes","-o","IdentitiesOnly=yes",
            "-o","StrictHostKeyChecking=yes","-o","ConnectTimeout=5",
            "-o","ExitOnForwardFailure=yes","-o","ForwardAgent=no",
            "-o","ForwardX11=no","-o","UpdateHostKeys=no",
            "-R",f"127.0.0.1:{remote_port}:127.0.0.1:{local_port}",
            f"{user}@{host}",shlex.quote(mac_python)+" -I -B -c "+shlex.quote(BOOTSTRAP)]
        payload = bundle_bytes(remote_port,token,artifact)
        # The prior clock check allowed a two-second difference. Let this
        # synthetic heartbeat age three seconds to avoid future timestamps.
        sleep(3)
        start = monotonic()
        result = subprocess.run(command,input=payload,capture_output=True,
                                timeout=45,check=False)
        if result.returncode != 0:
            raise RuntimeError(failure_code(result.returncode,result.stderr))
        if len(result.stdout)>4096:
            raise RuntimeError("oversized-remote-response")
        row = json.loads(result.stdout)
        expected = {"schema":"penny.qc-tunnel-fixture/v1",
                    "artifact_sha256":sha256(artifact).hexdigest(),
                    "unauthorized_rejected":True,"synthetic":True,
                    "production_authorized":False}
        if row != expected or calls != ["/api/chat"]:
            raise ValueError("Cross-host fixture evidence differs")
        return {**row,"status":"passed","round_trip_ms":round((monotonic()-start)*1000),
                "actual_model_inference":False}
    except Exception as exc:
        logger.error("QC tunnel qualification stopped (%s)",type(exc).__name__)
        if isinstance(exc,RuntimeError) and str(exc) in FAILURE_CODES:
            logger.error("Diagnostic: %s",str(exc))
        raise
    finally:
        if thread is not None:
            server.shutdown()
            thread.join(2)
        if server is not None:
            server.server_close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("host","user","identity","mac-python"):
        parser.add_argument("--"+name,required=True)
    args = parser.parse_args()
    try:
        if sys.platform != "linux":
            raise ValueError("Run on NucBox Linux")
        print(json.dumps(qualify(args.host,args.user,args.identity,args.mac_python),
                         sort_keys=True))
        return 0
    except Exception:
        return 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
