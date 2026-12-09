"""Read-only native card feed for the existing NucBox dashboard.

Uses the existing pinned owner SSH route to the headless MacBook. Never
dispatches, mutates SQLite, exports task bodies, or infers QC from task status.
"""
import json
import logging
from pathlib import Path
import shlex
import subprocess
from threading import Lock
from time import monotonic, time

logger = logging.getLogger(__name__)
REMOTE = """import json, sqlite3, time
from pathlib import Path
p = Path.home() / '.hermes/kanban/boards/penny-business/kanban.db'
if not p.is_file() or p.resolve(strict=True) != p:
    raise SystemExit(1)
with sqlite3.connect(p.as_uri()+'?mode=ro', uri=True, timeout=2) as conn:
    conn.execute('PRAGMA query_only=ON')
    conn.execute('PRAGMA trusted_schema=OFF')
    rows = conn.execute("SELECT id,title,status,assignee FROM tasks WHERE status != 'archived' ORDER BY id LIMIT 201").fetchall()
    if len(rows) > 200:
        raise SystemExit(2)
    cards = []
    for tid,title,status,assignee in rows:
        if any(type(x) is not str for x in (tid,title,status)) or (assignee is not None and type(assignee) is not str):
            raise SystemExit(3)
        cards.append(dict(id=tid,title=title[:160],status=status,assignee=assignee))
    print(json.dumps(dict(schema='penny-native-cards/v1', sampled_at=int(time.time()), cards=cards)))
"""
_last_attempt = None
_last = None
_lock = Lock()


def validate(row, now):
    """Allow only bounded display metadata with the original observation time."""
    try:
        if type(row) is not dict or set(row) != {"schema", "sampled_at", "cards"}:
            raise ValueError("Unexpected card feed")
        if row["schema"] != "penny-native-cards/v1" or type(row["sampled_at"]) is not int or not -2 <= now-row["sampled_at"] <= 45:
            raise ValueError("Card observation stale or foreign")
        cards = row["cards"]
        if type(cards) is not list or len(cards) > 200:
            raise ValueError("Card feed exceeds bound")
        seen = set()
        for card in cards:
            if type(card) is not dict or set(card) != {"id","title","status","assignee"}:
                raise ValueError("Unexpected card fields")
            for key, cap in (("id",80),("title",160),("status",40),("assignee",80)):
                value = card[key]
                if key == "assignee" and value is None:
                    continue
                if type(value) is not str or not value.strip() or len(value)>cap or any(ord(c)<32 for c in value):
                    raise ValueError("Unsafe card display metadata")
            if card["id"] in seen or card["status"] == "archived":
                raise ValueError("Duplicate or archived card")
            seen.add(card["id"])
        return row
    except Exception as exc:
        logger.warning("Native card feed refused (%s)",type(exc).__name__)
        return None


def fetch():
    """Fixed SSH command using the already verified NucBox owner identity."""
    home = Path.home()
    key = home/".ssh/penny_macbook_ed25519"
    if not key.is_file() or key.is_symlink():
        raise ValueError("Existing MacBook link unavailable")
    command = ["/usr/bin/ssh","-T","-F","/dev/null","-i",str(key),
        "-o","BatchMode=yes","-o","IdentitiesOnly=yes","-o","IdentityAgent=none",
        "-o","StrictHostKeyChecking=yes","-o","ConnectTimeout=4",
        "-o","ClearAllForwardings=yes","-o","ForwardAgent=no","-o","ForwardX11=no",
        "-o","UpdateHostKeys=no","chriswilson@192.168.50.59",
        "/usr/bin/python3 -I -B -c "+shlex.quote(REMOTE)]
    reply = subprocess.run(command,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                           stderr=subprocess.DEVNULL,timeout=8,check=True)
    if len(reply.stdout)>128*1024:
        raise ValueError("Oversized native card response")
    return json.loads(reply.stdout)


def observe_cards():
    """One bounded read every 15 seconds inside the current API service."""
    global _last_attempt,_last
    if not _lock.acquire(blocking=False):
        return validate(_last,int(time()))
    try:
        tick = monotonic()
        if _last_attempt is None or tick-_last_attempt>=15:
            _last_attempt=tick
            _last=None
            _last=validate(fetch(),int(time()))
        return validate(_last,int(time()))
    except Exception as exc:
        logger.warning("MacBook native card read unavailable (%s)",type(exc).__name__)
        return None
    finally:
        _lock.release()
