"""Guarded deploy: probe real v5 evidence before changing only the dashboard."""
import argparse
import importlib.util
import json
import logging
from pathlib import Path
import subprocess
import sys
import time
import urllib.request

from active_screen_install import install, restore
from stage_owner_dashboard_truth_v5 import stage

LOG = logging.getLogger(__name__)
UNIT = "penny-command-center.service"
BASE = "http://127.0.0.1:8788"
GARDEN = "t_165b8bf9"


def get(route):
    """Bounded local GET only; no proxy or arbitrary external URLs."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(BASE + route, timeout=6) as reply:
        data = reply.read(4*1024*1024 + 1)
    if len(data) > 4*1024*1024:
        raise ValueError("Dashboard reply too large")
    return data


def feed():
    return json.loads(get("/api/status")).get("company_metrics", {}).get("production_cards")


def command(*args):
    return subprocess.run(list(args), check=True, timeout=20, capture_output=True, text=True).stdout.strip()


def load_reader(root, work):
    """Load the staged reader with the existing installed memory validator."""
    sys.path.insert(0, str(root/"studio"))
    try:
        spec = importlib.util.spec_from_file_location(
            "penny_v5_preflight", work/"stage/studio/active_company_cards.py")
        if spec is None or spec.loader is None:
            raise ValueError("Staged reader unavailable")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    finally:
        sys.path.pop(0)


def garden_run(row, *, memory_required=False):
    """Require the live board's known failed assignment before any install."""
    if not isinstance(row, dict) or row.get("schema") != "penny-native-cards/v5":
        raise ValueError("No validated v5 feed")
    if memory_required and row.get("mac_memory") is None:
        raise ValueError("Previously available memory sample missing")
    matches = [c for c in row["cards"] if c["id"] == GARDEN]
    if len(matches) != 1 or not matches[0].get("last_run"):
        raise ValueError("Garden terminal-run evidence not available; inspect native run schema")
    run = matches[0]["last_run"]
    if run.get("outcome") == "unknown":
        raise ValueError("Garden terminal outcome not recognized")
    return run


def deploy(root, work, *, apply=False):
    changed = False
    try:
        if command("systemctl", "--user", "is-active", UNIT) != "active":
            raise ValueError("Existing dashboard not active")
        old = feed()
        if not isinstance(old, dict) or old.get("schema") != "penny-native-cards/v4":
            raise ValueError("Expected fresh v4 dashboard feed")
        if not -2 <= int(time.time()) - old["sampled_at"] <= 45:
            raise ValueError("Existing feed stale; stop")
        memory_required = old.get("mac_memory") is not None
        originals = stage(root, work)
        module = load_reader(root, work)
        sample = module.validate(module.fetch(), int(time.time()))
        run = garden_run(sample, memory_required=memory_required)
        print(json.dumps({"preflight":"passed","cards":len(sample["cards"]),
                          "garden_last_run":run,"memory_available":sample.get("mac_memory") is not None,
                          "work":str(work)}), flush=True)
        if not apply:
            print("STAGED ONLY; dashboard unchanged", flush=True)
            return
        # Existing installer validates original hashes and keeps exact backups.
        install(root, work, originals=originals)
        changed = True
        command("systemctl", "--user", "restart", UNIT)
        deadline = time.monotonic() + 60
        last = None
        while time.monotonic() < deadline:
            try:
                live = module.validate(feed(), int(time.time()))
                current_run = garden_run(live, memory_required=memory_required)
                if current_run["id"] < run["id"]:
                    raise ValueError("Served terminal evidence predates preflight")
                if get("/app.js") != (work/"stage/web/app.js").read_bytes():
                    raise ValueError("Served JavaScript differs from staged bytes")
                print(json.dumps({"status":"live_api_and_assets_verified","cards":len(live["cards"]),
                                  "garden_last_run":current_run,"memory_available":live.get("mac_memory") is not None,
                                  "backup":str(work),"physical_browser_verified":False}), flush=True)
                return
            except Exception as exc:
                last = str(exc)
                time.sleep(3)
        raise RuntimeError("Live v5 acceptance failed: " + str(last))
    except Exception:
        LOG.exception("Dashboard truth deployment stopped")
        if changed:
            # Restore only exact staged bytes, and restart only this service.
            restore(root, work)
            command("systemctl", "--user", "restart", UNIT)
            print("ROLLED BACK dashboard files and restarted existing service", flush=True)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    try:
        deploy(args.root.resolve(strict=True), args.work.resolve(strict=True), apply=args.apply)
        return 0
    except Exception:
        return 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
