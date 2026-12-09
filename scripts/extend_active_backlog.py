"""Extend the existing live admission projection to the approved backlog keys."""
import argparse
import ast
from hashlib import sha256
import json
import logging
from pathlib import Path

from active_screen_install import install
from owner_backlog_specs import KEYS
from patch_active_queue_admission import replace

LOG = logging.getLogger(__name__)
NAME = "studio/active_company_cards.py"


def extend(source):
    if "penny-native-cards/v2" not in source:
        raise ValueError("Install existing admission projection first")
    source = replace(source, "def admission(tid, status):",
        "BACKLOG = frozenset("+repr(KEYS)+")\ndef admission(tid, status, key):")
    source = replace(source, "tid not in PLANNED:",
        "(tid not in PLANNED and key not in BACKLOG):")
    source = replace(source, "SELECT id,title,status,assignee FROM tasks",
        "SELECT id,title,status,assignee,idempotency_key FROM tasks")
    source = replace(source, "for tid,title,status,assignee in rows:",
        "for tid,title,status,assignee,key in rows:")
    source = replace(source, "admission(tid,status)", "admission(tid,status,key)")
    compile(source, NAME, "exec")
    tree = ast.parse(source)
    remote = next(n.value for n in tree.body if isinstance(n, ast.Assign)
                  and any(isinstance(t, ast.Name) and t.id=="REMOTE" for t in n.targets))
    compile(ast.literal_eval(remote), "remote backlog probe", "exec")
    return source


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root",required=True,type=Path)
    parser.add_argument("--work",required=True,type=Path)
    args = parser.parse_args()
    try:
        root=args.root.resolve(strict=True)
        work=args.work.resolve(strict=True)
        original=(root/NAME).read_bytes()
        desired=extend(original.decode())
        target=work/"stage"/NAME
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_text(desired,encoding="utf-8")
        (work/"files.json").write_text(json.dumps([NAME]))
        install(root,work,originals={NAME:sha256(original).hexdigest()})
        LOG.info("Backlog projection installed; native task state untouched")
        return 0
    except Exception:
        LOG.exception("Backlog display update stopped")
        return 1


if __name__=="__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
