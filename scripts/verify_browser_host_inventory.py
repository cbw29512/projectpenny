"""Read-only NucBox installed browser identity verification.

The revision marker describes a three-module protocol delta over the original
installation, not a full checkout of the newer commit. Verify actual bytes.
Never publish keys, configuration contents or candidate artifacts.
"""
import argparse
from hashlib import sha256
import json
import logging
import os
from pathlib import Path
import re
import stat
import subprocess
import sys

logger = logging.getLogger(__name__)
BASE = "2ff1b69c5345c4826b38490b8bdbea34a2135cee"
REV = "604fb91c3e69ce08c17d2a49d7ce1f0b669ed9ae"
TARGET = Path("/opt/penny-browser-link")
ACCOUNT = "penny-browser-link"
SOURCE = "192.168.50.59"
DELTA = frozenset("penny/qc/"+name+".py" for name in
                  ("browser_entrypoint","browser_target","browser_ssh"))
SCRIPTS = ("scripts/run_profit_browser_trial.py","scripts/browser_qc_run.mjs",
    "scripts/browser_qc_dom.mjs","scripts/browser_qc_layout.mjs","scripts/browser_qc_pipe.mjs")
LAUNCHERS = ("run-browser","isolated-browser","isolated-browser-root")
SETTINGS = ("authenticationmethods publickey","pubkeyauthentication yes",
    "passwordauthentication no","kbdinteractiveauthentication no","disableforwarding yes",
    "allowtcpforwarding no","allowstreamlocalforwarding no","allowagentforwarding no",
    "x11forwarding no","permittty no","permittunnel no","permituserrc no",
    "permituserenvironment no","strictmodes yes","maxsessions 1",
    "authorizedkeyscommand none","trustedusercakeys none",
    "forcecommand /opt/penny-browser-link/run-browser",
    "authorizedkeysfile /etc/ssh/penny-browser-link.authorized_keys")


def inventory(names):
    """Explicit install manifest: original source plus only the approved delta."""
    if (len(names)!=len(set(names)) or not DELTA.issubset(names)
            or any(not re.fullmatch(r"penny/(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_.-]+",p)
                   or any(part in (".","..") for part in p.split("/")) for p in names)):
        raise ValueError("Unexpected original browser package inventory")
    rows = {p:(REV if p in DELTA else BASE,p) for p in (*names,*SCRIPTS)}
    rows.update({p:(BASE,"deployment/browser/"+p) for p in LAUNCHERS})
    return rows


def checked_bytes(path):
    """Root-owned canonical ordinary source, including protected ancestors."""
    if path.resolve(strict=True)!=path:
        raise ValueError("Noncanonical installed browser path: "+str(path))
    for p in (path,*path.parents):
        info=p.stat()
        if info.st_uid!=0 or info.st_mode&0o022:
            raise ValueError("Writable browser source or ancestry: "+str(p))
    info=path.stat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink!=1:
        raise ValueError("Unexpected installed browser source type")
    return path.read_bytes()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo",required=True,type=Path)
    args=parser.parse_args()
    try:
        if sys.platform!="linux" or os.getuid()==0:
            raise ValueError("Run as NucBox owner; sudo only for protected checks")
        repo=args.repo.resolve(strict=True)
        def git(*a):
            return subprocess.check_output(["git","-C",str(repo),*a],timeout=20)
        def elevated(*a):
            return subprocess.check_output(["/usr/bin/sudo",*a],timeout=30)
        if checked_bytes(TARGET/"revision")!=REV.encode()+b"\n":
            raise ValueError("Unexpected protocol revision marker")
        rows=inventory(git("ls-tree","-r","--name-only",BASE,"--","penny").decode().splitlines())
        hashes={}
        for path,(revision,source) in sorted(rows.items()):
            raw=checked_bytes(TARGET/path)
            if raw!=git("show",revision+":"+source):
                raise ValueError("Installed source differs: "+path)
            hashes[path]=sha256(raw).hexdigest()
        # No untracked Python modules, launchers, or cached executable code.
        actual={str(p.relative_to(TARGET)) for root in ("penny","scripts")
                for p in (TARGET/root).rglob("*") if not p.is_dir() or p.is_symlink()}
        if actual!=set(rows)-set(LAUNCHERS):
            raise ValueError("Unexpected installed browser package files")
        cfg=json.loads(checked_bytes(TARGET/"browser.json"))
        if (set(cfg)!={"host_netns","node"} or cfg["host_netns"]!=os.readlink("/proc/self/ns/net")
                or cfg["node"]!=str(Path("/usr/bin/node").resolve(strict=True))):
            raise ValueError("Browser config differs from current host identity")
        # Exact active SSH and sudo configuration, not only the held copies.
        for path in ("/etc/ssh/sshd_config.d/92-penny-browser-link.conf",
                     "/etc/sudoers.d/penny-browser-link","/etc/ssh/penny-browser-link.authorized_keys"):
            if elevated("/usr/bin/realpath","-e",path).decode().strip()!=path:
                raise ValueError("Noncanonical activated access configuration")
            owner,mode,links,kind=elevated("/usr/bin/stat","-c","%u %a %h %F",path).decode().strip().split(" ",3)
            if owner!="0" or int(mode,8)&0o022 or links!="1" or kind!="regular file":
                raise ValueError("Unprotected activated access configuration")
        for path,name in (("/etc/ssh/sshd_config.d/92-penny-browser-link.conf","penny-browser-link.conf"),
                          ("/etc/sudoers.d/penny-browser-link","penny-browser-link.sudoers")):
            if elevated("/usr/bin/cat",path)!=git("show",BASE+":deployment/browser/"+name):
                raise ValueError("Activated access configuration differs")
        effective=elevated("/usr/sbin/sshd","-T","-C",f"user={ACCOUNT},host=penny-reviewer,addr={SOURCE}").decode().splitlines()
        if not set(SETTINGS).issubset(effective):
            raise ValueError("Effective SSH restrictions differ")
        auth=elevated("/usr/bin/cat","/etc/ssh/penny-browser-link.authorized_keys")
        if not re.fullmatch(rb'from="192\.168\.50\.59",restrict ssh-ed25519 [A-Za-z0-9+/=]+ penny-browser-link\n',auth):
            raise ValueError("Unexpected browser authorized key scope")
        fingerprint=elevated("/usr/bin/ssh-keygen","-lf","/etc/ssh/penny-browser-link.authorized_keys").decode().split()
        if len(fingerprint)<2 or fingerprint[1]!="SHA256:0M4aGaI2AL2FSe3CKLiEobqFcd6dHREX1/YkUjIPXU4":
            raise ValueError("Browser authorized public key differs from approved identity")
        elevated("/usr/bin/sudo","-l","-U",ACCOUNT,str(TARGET/"isolated-browser-root"))
        for command in ([str(TARGET/"isolated-browser-root"),"extra"],["/bin/sh"]):
            if subprocess.run(["/usr/bin/sudo","-l","-U",ACCOUNT,*command],
                              capture_output=True,timeout=30).returncode==0:
                raise ValueError("Excess browser privilege delegation")
        if subprocess.check_output(["id","-Gn",ACCOUNT],text=True).strip()!=ACCOUNT:
            raise ValueError("Unexpected browser supplementary groups")
        report={"schema":"penny.browser-host-inventory/v1","base_revision":BASE,
                "protocol_revision":REV,"files":hashes,"ssh_restrictions_verified":True,
                "authorized_key_record_sha256":sha256(auth).hexdigest(),
                "sudo_scope_verified":True,"current_host_namespace_verified":True,
                "complete_hostile_html_isolation_verified":False,"production_authorized":False}
        print(json.dumps(report,sort_keys=True,separators=(",",":")))
        return 0
    except Exception as exc:
        logger.error("Browser host inventory refused: %s",str(exc)[:300])
        return 1


if __name__=="__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
