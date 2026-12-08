"""MacBook-side local forwarding process; trusted qualification only."""
import logging
from pathlib import Path
import socket
import subprocess
from time import monotonic, sleep

logger = logging.getLogger(__name__)


def command(host,user,key,known,local_port,qc_port):
    return ["/usr/bin/ssh","-NT","-F","/dev/null","-i",str(key),
        "-o","BatchMode=yes","-o","IdentitiesOnly=yes","-o","IdentityAgent=none",
        "-o","StrictHostKeyChecking=yes","-o","UserKnownHostsFile="+str(known),
        "-o","GlobalKnownHostsFile=/dev/null","-o","HostKeyAlgorithms=ssh-ed25519",
        "-o","ExitOnForwardFailure=yes","-o","ConnectTimeout=5",
        "-o","ForwardAgent=no","-o","ForwardX11=no","-o","UpdateHostKeys=no",
        "-L",f"127.0.0.1:{local_port}:127.0.0.1:{qc_port}",f"{user}@{host}"]


def inspect_over_local_forward(cfg,inspect):
    process = None
    try:
        key = Path(cfg["key"]).expanduser()
        known = Path(cfg["known"]).expanduser()
        if not all(p.is_file() and not p.is_symlink() for p in (key,known)):
            raise ValueError("Missing dedicated link identity or host pin")
        # Reserve an available client-side port. If another listener wins the
        # race, ExitOnForwardFailure refuses the tunnel; never use that port.
        with socket.socket() as sock:
            sock.bind(("127.0.0.1",0))
            port = sock.getsockname()[1]
        process = subprocess.Popen(command(cfg["host"],cfg["user"],key,known,
            port,cfg["qc_port"]),stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL)
        deadline = monotonic()+10
        while monotonic()<deadline:
            if process.poll() is not None:
                raise RuntimeError("local-forward-start-failed")
            try:
                with socket.create_connection(("127.0.0.1",port),timeout=0.2):
                    break
            except OSError:
                sleep(0.1)
        else:
            raise RuntimeError("local-forward-not-ready")
        # The fresh random bearer token and exact synthetic artifact are
        # checked by the existing client; a listener alone never proves success.
        if process.poll() is not None:
            raise RuntimeError("local-forward-start-failed")
        return inspect(port,cfg["token"],cfg["artifact"].encode("ascii"))
    except Exception as exc:
        logger.warning("Mac local QC forward stopped (%s)",type(exc).__name__)
        raise
    finally:
        if process is not None:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=3)
