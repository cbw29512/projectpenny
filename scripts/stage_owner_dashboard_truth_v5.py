"""Stage only a memory-aware v4 -> v5 dashboard migration."""
import argparse
from hashlib import sha256
import json
import logging
from pathlib import Path
import re
import subprocess

from active_screen_install import checked
from dashboard_truth_v5_reader import upgrade_v5_reader

ROOT = Path(__file__).resolve().parent
FILES = ("studio/active_company_cards.py", "web/app.js")
LOG = logging.getLogger(__name__)


def upgrade_v5_js(source, renderer):
    """Retire only the two active display functions; preserve other code."""
    try:
        # Observed live JS contains exactly these two v4 checks and one
        # dedicated memory-render call. Never remove the memory helper.
        memory_call = "pennyRenderMacMemory(view.feed?.mac_memory,Math.floor(Date.now()/1000));"
        if (source.count("penny-native-cards/v4") != 2 or
                source.count(memory_call) != 1 or
                "function pennyTruthV5Project(" in source):
            raise ValueError("Expected live v4 memory-aware renderer")
        for name in ("renderPennyCards", "renderCompanyMetrics"):
            pattern = r"(?m)^function[ \t]+" + name + r"[ \t]*\("
            if len(re.findall(pattern, source)) != 1:
                raise ValueError("Expected one active " + name)
            source = re.sub(pattern, "function pennyTruthV5Retired" + name + "(", source)
        # The old v4 guards are updated too, but their renderers are no longer
        # called. Existing memory function, fetch loop and listeners stay.
        return source.replace("penny-native-cards/v4", "penny-native-cards/v5") + "\n" + renderer
    except Exception:
        LOG.exception("Memory-aware JS migration refused")
        raise


def stage(root, work):
    try:
        if root == work or root.is_relative_to(work) or work.is_relative_to(root):
            raise ValueError("Separate work directory required")
        old = {name: checked(root, name).read_bytes() for name in FILES}
        new = {
            FILES[0]: upgrade_v5_reader(old[FILES[0]].decode(), (ROOT/"dashboard_run_evidence.py").read_text()),
            FILES[1]: upgrade_v5_js(old[FILES[1]].decode(), (ROOT/"owner_dashboard_truth_v5.js").read_text()),
        }
        folder = work/"stage"
        folder.mkdir(mode=0o700)
        for name, source in new.items():
            target = folder/name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(source, encoding="utf-8")
        subprocess.run(["node", "--check", str(folder/FILES[1])], check=True, timeout=15)
        (work/"files.json").write_text(json.dumps(list(FILES)))
        return {name: sha256(raw).hexdigest() for name, raw in old.items()}
    except Exception:
        LOG.exception("v5 staging refused; live files unchanged")
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = stage(args.root.resolve(strict=True), args.work.resolve(strict=True))
        print(json.dumps({"status":"staged","files":list(result),"live_verified":False}))
        return 0
    except Exception:
        return 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
