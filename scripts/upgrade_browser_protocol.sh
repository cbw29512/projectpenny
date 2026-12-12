#!/usr/bin/env bash
# Upgrade the three protocol modules on the already qualified, held NucBox.
# No package installation, SSH policy modification, or production task release.
set -Eeuo pipefail
umask 077
OLD=2ff1b69c5345c4826b38490b8bdbea34a2135cee
REV=604fb91c3e69ce08c17d2a49d7ce1f0b669ed9ae
TARGET=/opt/penny-browser-link
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
[[ $# = 0 && "$(uname -s)" = Linux && "$(id -u)" != 0 ]]
WORK="$(mktemp -d "$HOME/penny-browser-protocol.XXXXXXXX")"
trap 'echo "Protocol upgrade stopped at line $LINENO; evidence: $WORK" >&2; sudo journalctl -u penny-browser-exchange.service -n 20 --no-pager || true' ERR
echo "Private upgrade evidence: $WORK"
sudo -v
[[ "$(sudo cat "$TARGET/revision")" = "$OLD" ]]
# This is an exact previously qualified protocol-only delta, not a whole-tree
# replacement. Fetch and verify immutable objects before the owner write.
git -C "$ROOT" cat-file -e "$REV^{commit}"
NAMES=(browser_entrypoint.py browser_target.py browser_ssh.py)
for name in "${NAMES[@]}"; do
    git -C "$ROOT" show "$OLD:penny/qc/$name" > "$WORK/$name.old"
    git -C "$ROOT" show "$REV:penny/qc/$name" > "$WORK/$name"
    sudo cmp "$WORK/$name.old" "$TARGET/penny/qc/$name"
    /usr/bin/python3 -m py_compile "$WORK/$name"
done
if systemctl is-active --quiet penny-browser-exchange.service; then
    echo "Existing browser exchange active; refuse maintenance" >&2
    exit 1
fi
# The endpoint uses this same nonblocking flock. The owner upgrade locks it
# before writing and verifies it is the actual private regular lock file.
sudo /usr/bin/python3 -I -B - "$WORK" "$OLD" "$REV" <<'PY'
import fcntl
import os
from pathlib import Path
import pwd
import shutil
import stat
import subprocess
import sys

work, old, rev = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
target = Path("/opt/penny-browser-link")
names = ("browser_entrypoint.py", "browser_target.py", "browser_ssh.py")
account = pwd.getpwnam("penny-browser-link")
lock = Path("/var/lib/penny-browser-link/research.lock")
backup = target / "held" / ("protocol-backup-" + old)
fd = os.open(lock, os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK)
changed = []
try:
    info = os.fstat(fd)
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != account.pw_uid
            or info.st_nlink != 1 or info.st_mode & 0o077):
        raise ValueError("Unsafe existing admission lock")
    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    if subprocess.run(["/usr/bin/systemctl", "is-active", "--quiet",
                       "penny-browser-exchange.service"]).returncode == 0:
        raise RuntimeError("Concurrent browser exchange")
    if (target / "revision").read_text() != old + "\n":
        raise ValueError("Runtime changed before maintenance")
    backup.mkdir(mode=0o700)
    for name in names:
        path = target / "penny/qc" / name
        if path.resolve(strict=True) != path or path.stat().st_uid != 0:
            raise ValueError("Unprotected browser source")
        raw = path.read_bytes()
        if raw != (work / (name + ".old")).read_bytes():
            raise ValueError("Installed protocol source differs")
        (backup / name).write_bytes(raw)
        (backup / name).chmod(0o600)
    (backup / "revision").write_text(old + "\n")
    def publish(path, raw):
        import tempfile
        fd2, temp = tempfile.mkstemp(prefix=".protocol-", dir=path.parent)
        try:
            with os.fdopen(fd2, "wb") as stream:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
            os.chmod(temp, 0o644)
            os.replace(temp, path)
        finally:
            if os.path.exists(temp):
                os.unlink(temp)
    try:
        for name in names:
            path = target / "penny/qc" / name
            publish(path, (work / name).read_bytes())
            changed.append(name)
            if path.read_bytes() != (work / name).read_bytes():
                raise RuntimeError("Protocol readback differs")
        subprocess.run(["/usr/bin/sudo", "-u", account.pw_name,
            "/usr/bin/python3", "-I", "-B", "-c",
            'import sys; sys.path.insert(0,"/opt/penny-browser-link"); from penny.qc.browser_entrypoint import installed_revision; from penny.qc.browser_target import serve_browser_once'],
            check=True, timeout=15)
        publish(target / "revision", (rev + "\n").encode())
        if (target / "revision").read_text() != rev + "\n":
            raise RuntimeError("Revision readback differs")
    except Exception:
        for name in reversed(changed):
            publish(target / "penny/qc" / name, (backup / name).read_bytes())
        publish(target / "revision", (old + "\n").encode())
        raise
finally:
    os.close(fd)
PY
echo "PROTOCOL UPGRADE INSTALLED: $REV"
echo "Browser service remains on-demand; no production release."
