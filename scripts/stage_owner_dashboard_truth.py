"""Stage v4 truth projection against the established v3 dashboard only."""
import argparse
import ast
from hashlib import sha256
import json
import logging
from pathlib import Path
import re
import subprocess

from active_screen_install import checked, install
from patch_active_queue_admission import replace

ROOT = Path(__file__).resolve().parent
FILES = ("studio/active_company_cards.py", "web/app.js")
LOG = logging.getLogger(__name__)


def upgrade_reader(src, helper):
    """Keep the existing SSH route and SQLite read-only transaction."""
    try:
        tree = ast.parse(src)
        remote = next(n for n in tree.body if isinstance(n, ast.Assign) and
                      any(isinstance(t, ast.Name) and t.id == "REMOTE" for t in n.targets))
        body = ast.literal_eval(remote.value)
        if "penny-native-cards/v3" not in body or "conn.execute('BEGIN')" not in body:
            raise ValueError("Expected installed v3 transactional card reader")
        body = replace(body, "        card.update(card_evidence(",
                       "        card.update(project_run(conn,card,sampled))\n"
                       "        card.update(card_evidence(")
        body = helper + "\n" + body.replace("penny-native-cards/v3", "penny-native-cards/v4")
        compile(body, "remote card probe", "exec")
        lines = src.splitlines(keepends=True)
        src = "".join(lines[:remote.lineno-1]) + helper + "\nREMOTE = " + repr(body) + "\n" + "".join(lines[remote.end_lineno:])
        src = src.replace("penny-native-cards/v3", "penny-native-cards/v4")
        src = replace(src, '{"id","title","status","assignee","admission","receipt","input_requested"}',
                      '{"id","title","status","assignee","admission","receipt","input_requested","claim","last_run"}')
        src = replace(src, '            if card["id"] in seen',
                      '            if not valid_run(card,row["sampled_at"]):\n'
                      '                raise ValueError("Invalid native run evidence")\n'
                      '            if card["id"] in seen')
        compile(src, FILES[0], "exec")
        return src
    except Exception:
        LOG.exception("Unknown native projection; no dashboard changes made")
        raise


def upgrade_js(src, renderer):
    """Preserve owner-local extensions; retire only active named renderers."""
    try:
        if "function pennyTruthProject(" in src:
            raise ValueError("Truth renderer already installed")
        for name in ("renderCompanyMetrics", "renderPennyCards"):
            pattern = r"(?m)^function[ \t]+" + name + r"[ \t]*\("
            matches = list(re.finditer(pattern, src))
            if len(matches) != 1:
                raise ValueError("Expected exactly one active " + name)
            src = re.sub(pattern, "function pennyTruthRetired" + name + "(", src)
        return src + "\n" + renderer
    except Exception:
        LOG.exception("Dashboard renderer revision refused")
        raise


def stage(root, work, apply=False):
    try:
        if root == work or root.is_relative_to(work) or work.is_relative_to(root):
            raise ValueError("Separate work directory required")
        old = {name: checked(root, name).read_bytes() for name in FILES}
        new = {
            FILES[0]: upgrade_reader(old[FILES[0]].decode(), (ROOT/"dashboard_run_evidence.py").read_text()),
            FILES[1]: upgrade_js(old[FILES[1]].decode(), (ROOT/"owner_dashboard_truth.js").read_text()),
        }
        folder = work/"stage"
        folder.mkdir(mode=0o700)
        for name, source in new.items():
            target = folder/name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(source, encoding="utf-8")
        subprocess.run(["node", "--check", str(folder/FILES[1])], check=True, timeout=15)
        (work/"files.json").write_text(json.dumps(list(FILES)))
        if apply:
            install(root, work, originals={name: sha256(raw).hexdigest() for name, raw in old.items()})
        return {"status":"installed" if apply else "staged","files":list(FILES),
                "live_verified":False,"worker_services_changed":False}
    except Exception:
        LOG.exception("Truth gate staging refused")
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    try:
        print(json.dumps(stage(args.root.resolve(strict=True), args.work.resolve(strict=True), args.apply)))
        return 0
    except Exception:
        return 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
