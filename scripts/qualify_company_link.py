#!/usr/bin/env python3
"""Read-only NucBox -> MacBook SSH qualification; no task/service mutation."""
import argparse
from hashlib import sha256
import json
import logging
from pathlib import Path
import re
import secrets
import shlex
import subprocess
import sys
from time import monotonic, time

logger = logging.getLogger(__name__)
SCHEMA = "penny.company-link-probe/v1"
# Fixed remote code; the only stdin is a fresh synthetic challenge. No
# production evidence, credentials, shell instructions or writes are sent.
REMOTE = """
import getpass, hashlib, json, re, sys, time
raw = sys.stdin.buffer.read(65)
if re.fullmatch(rb'[0-9a-f]{64}', raw) is None:
    raise SystemExit(2)
print(json.dumps({"schema":"penny.company-link-probe/v1",
    "platform":sys.platform,"user":getpass.getuser(),
    "challenge_sha256":hashlib.sha256(raw).hexdigest(),
    "checked_at":int(time.time())}, separators=(",",":")))
"""


def validate_reply(raw, nonce, user, *, sent_at, received_at, max_skew):
    try:
        if type(raw) is not bytes or not 0 < len(raw) <= 4096:
            raise ValueError("Invalid SSH response size")
        row = json.loads(raw.decode("utf-8"))
        if (type(row) is not dict or set(row) !=
                {"schema","platform","user","challenge_sha256","checked_at"}
                or row["schema"] != SCHEMA or row["platform"] != "darwin"
                or row["user"] != user
                or row["challenge_sha256"] != sha256(nonce).hexdigest()):
            raise ValueError("SSH challenge or target identity differs")
        stamp = row["checked_at"]
        if (type(stamp) is not int or received_at < sent_at
                or not sent_at-max_skew <= stamp <= received_at+max_skew):
            raise ValueError("Host clocks outside configured tolerance")
        return row
    except Exception as exc:
        logger.warning("SSH link response refused (%s)", type(exc).__name__)
        raise


def probe(host, user, key, *, max_skew=2):
    try:
        if (not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9.-]{0,252}", host)
                or not re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_-]{0,63}", user)
                or type(max_skew) is not int or not 0 <= max_skew <= 10):
            raise ValueError("Invalid link probe configuration")
        key = Path(key).expanduser()
        if not key.is_absolute() or not key.is_file() or key.is_symlink():
            raise ValueError("Existing explicit SSH identity required")
        # Use the existing known_hosts entry; refuse unknown/changed host keys.
        # Disable forwarding, agent access, interactive prompts and user SSH config.
        command = ["ssh","-T","-F","/dev/null","-i",str(key),
            "-o","BatchMode=yes","-o","IdentitiesOnly=yes",
            "-o","StrictHostKeyChecking=yes","-o","ConnectTimeout=5",
            "-o","ClearAllForwardings=yes","-o","ForwardAgent=no",
            "-o","ForwardX11=no","-o","UpdateHostKeys=no",f"{user}@{host}",
            "/usr/bin/python3 -I -B -c " + shlex.quote(REMOTE)]
        nonce = secrets.token_hex(32).encode("ascii")
        start = monotonic()
        sent = int(time())
        response = subprocess.run(command,input=nonce,capture_output=True,
                                  timeout=15,check=False)
        received = int(time())
        if response.returncode != 0:
            # Never emit remote stderr, potentially containing private paths.
            raise RuntimeError("SSH transport or remote probe failed")
        validate_reply(response.stdout,nonce,user,sent_at=sent,
                       received_at=received,max_skew=max_skew)
        return {"schema":SCHEMA,"status":"passed","round_trip_ms":round(
                (monotonic()-start)*1000),"target_platform":"darwin",
                "clock_tolerance_seconds":max_skew,
                "production_authorized":False}
    except Exception as exc:
        logger.error("Company link probe stopped (%s): %s",type(exc).__name__,
                     "check existing SSH identity, host key, connectivity and clock")
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host",required=True)
    parser.add_argument("--user",required=True)
    parser.add_argument("--identity",required=True)
    args = parser.parse_args()
    try:
        if sys.platform != "linux":
            raise ValueError("Run this probe on NucBox Linux")
        print(json.dumps(probe(args.host,args.user,args.identity),sort_keys=True))
        return 0
    except Exception as exc:
        logger.error("Link not qualified (%s)",type(exc).__name__)
        return 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
