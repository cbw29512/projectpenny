"""Make the existing native queue show held production separately from failures.

Read the installed native policy on the MacBook; never release or create a task.
Run on the NucBox dashboard owner account. Only dashboard files are changed.
"""
import argparse
import ast
from hashlib import sha256
import json
import logging
from pathlib import Path
import subprocess

from active_screen_install import install

LOG = logging.getLogger(__name__)
FILES = ("studio/active_company_cards.py", "web/app.js")
PLANNED = ("t_195fa06f", "t_36b0a252", "t_3992166d", "t_a05cae8f",
           "t_cf30ef80", "t_9c06c12f", "t_a749b34c", "t_c7caddb7")


def replace(src, old, new):
    if src.count(old) != 1:
        raise ValueError("Unexpected installed anchor: " + old[:80])
    return src.replace(old, new, 1)


def patch_python(src):
    # Use the same approved policy loader used by the real native worker.
    helper = """import sys, logging
sys.path.insert(0, str(Path.home()/'.hermes/hermes-agent'))
logging.disable(logging.WARNING)
PLANNED = frozenset(""" + repr(PLANNED) + """)
def admission(tid, status, assignee, key):
    # Native owner backlog identity is display metadata, never authority.
    planned = tid in PLANNED or (assignee == 'penny' and
        isinstance(key, str) and key.startswith('owner-backlog-v1:') and
        len(key) > len('owner-backlog-v1:'))
    if status != 'blocked' or not planned:
        return 'not_applicable'
    try:
        from penny.qc.bound_runtime_policy import load_policy
        load_policy(tid)
        return 'policy_valid'
    except FileNotFoundError:
        return 'policy_missing'
    except Exception:
        return 'policy_unavailable'
"""
    src = replace(src, "p = Path.home() / '.hermes/kanban/boards/penny-business/kanban.db'",
                  helper + "\np = Path.home() / '.hermes/kanban/boards/penny-business/kanban.db'")
    src = replace(src, "SELECT id,title,status,assignee FROM tasks",
                  "SELECT id,title,status,assignee,idempotency_key FROM tasks")
    src = replace(src, "for tid,title,status,assignee in rows:",
                  "for tid,title,status,assignee,key in rows:")
    src = replace(src, "status=status,assignee=assignee))",
                  "status=status,assignee=assignee,admission=admission(tid,status,assignee,key)))")
    src = src.replace("penny-native-cards/v1", "penny-native-cards/v2")
    src = replace(src, '{"id","title","status","assignee"}',
                  '{"id","title","status","assignee","admission"}')
    src = replace(src, '            if card["id"] in seen',
                  '            if card["admission"] not in ("not_applicable","policy_valid","policy_missing","policy_unavailable"):\n'
                  '                raise ValueError("Invalid admission evidence")\n'
                  '            if card["id"] in seen')
    src = replace(src, "stderr=subprocess.PIPE,timeout=8,check=False)",
                  "stderr=subprocess.PIPE,timeout=12,check=False)")
    compile(src, FILES[0], "exec")
    # Compile the separately executed SSH payload too.
    tree = ast.parse(src)
    remote = next(n.value for n in tree.body if isinstance(n, ast.Assign)
                  and any(isinstance(t, ast.Name) and t.id == "REMOTE" for t in n.targets))
    compile(ast.literal_eval(remote), "native remote card probe", "exec")
    return src


def patch_js(src):
    src = replace(src, "feed?.schema==='penny-native-cards/v1'",
                  "feed?.schema==='penny-native-cards/v2'")
    src = replace(src, "['queue','QUEUE']", "['queue','QUEUE / HELD']")
    src = replace(src, "    buckets[lane].push(row);",
                  "    if(status==='blocked'&&row.admission==='policy_missing')lane='queue';\n"
                  "    buckets[lane].push(row);")
    src = replace(src, "const detail=['done','completed'].includes(row.status)?",
                  "const detail=row.status==='blocked'&&row.admission==='policy_missing'?"
                  "'HELD · awaiting QC policy':\n          ['done','completed'].includes(row.status)?")
    # Capacity rotation keeps the entire native backlog accessible.
    return src


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--work", required=True, type=Path)
    args = parser.parse_args()
    try:
        root = args.root.resolve(strict=True)
        work = args.work.resolve(strict=True)
        originals = {name:(root/name).read_bytes() for name in FILES}
        desired = (patch_python(originals[FILES[0]].decode()),
                   patch_js(originals[FILES[1]].decode()))
        for name, source in zip(FILES, desired):
            dest = work/"stage"/name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(source, encoding="utf-8")
        subprocess.run(["node","--check",str(work/"stage"/FILES[1])],
                       check=True,timeout=15)
        (work/"files.json").write_text(json.dumps(list(FILES)))
        install(root, work, originals={name:sha256(raw).hexdigest()
                                       for name,raw in originals.items()})
        LOG.info("Queue display updated; no native tasks or policies changed")
        return 0
    except Exception:
        LOG.exception("Queue display update refused")
        return 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
