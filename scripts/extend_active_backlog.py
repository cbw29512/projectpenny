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
    try:
        # v3/v4 encode the remote program as a repr string. Decode first
        # so source anchors are independent of outer string escaping.
        tree=ast.parse(source)
        node=next(n for n in tree.body if isinstance(n,ast.Assign)
            and any(isinstance(t,ast.Name) and t.id=="REMOTE" for t in n.targets))
        body=ast.literal_eval(node.value)
        if not any("penny-native-cards/v"+v in body for v in ("2","3","4")):
            raise ValueError("Install existing admission projection first")
        if "BACKLOG = frozenset(" in body:
            if ("BACKLOG = frozenset("+repr(KEYS)+")" not in body
                    or "def admission(tid, status, key):" not in body):
                raise ValueError("Existing backlog projection differs")
            return source
        body=replace(body,"def admission(tid, status):",
            "BACKLOG = frozenset("+repr(KEYS)+")\ndef admission(tid, status, key):")
        body=replace(body,"tid not in PLANNED:",
            "(tid not in PLANNED and key not in BACKLOG):")
        body=replace(body,"SELECT id,title,status,assignee FROM tasks",
            "SELECT id,title,status,assignee,idempotency_key FROM tasks")
        body=replace(body,"for tid,title,status,assignee in rows:",
            "for tid,title,status,assignee,key in rows:")
        body=replace(body,"admission(tid,status)","admission(tid,status,key)")
        compile(body,"remote backlog probe","exec")
        lines=source.splitlines(keepends=True)
        source="".join(lines[:node.lineno-1])+"REMOTE = "+repr(body)+"\n"+"".join(lines[node.end_lineno:])
        compile(source,NAME,"exec")
        return source
    except Exception:
        LOG.exception("Backlog projection refused")
        raise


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
