"""Install the exact qualified bound runtime while all business cards stay held."""
import argparse
from contextlib import closing
import json
import logging
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import time

from bound_install_files import digest, install_files, plan_files, restore_files, read_path, write_atomic
from bound_install_inventory import validate_namespace
from stage_bound_install import PIN, TARGETS, git, verify_pass
from bound_package_inventory import package_paths, verify_probe_revision

logger = logging.getLogger(__name__)


def verified_rows(repo, probe, bundle, live, revision):
    verify_probe_revision(probe, revision)
    manifest = json.loads(read_path(bundle, "manifest.json"))
    if (manifest.get("schema") != "penny.bound-install-stage/v1"
            or manifest.get("penny_revision") != revision
            or manifest.get("hermes_revision") != PIN
            or manifest.get("commissioned") is not False
            or manifest.get("live_mutation") is not False
            or manifest.get("qualification_log_sha256") != verify_pass(probe)
            or git(live, "rev-parse", "HEAD").decode().strip() != PIN):
        raise ValueError("Staged qualification identity mismatch")
    names = package_paths(repo, revision)
    validate_namespace(live, names)
    expected = set(TARGETS) | set(names)
    rows = manifest["files"]
    if len(rows) != len(expected) or {r["path"] for r in rows} != expected:
        raise ValueError("Unexpected staged install inventory")
    for row in rows:
        name = row["path"]
        approved = read_path(probe / "source", name)
        if approved is None or digest(approved) != row["after_sha256"]:
            raise ValueError("Qualified source changed: " + name)
        if name in names and git(repo, "show", revision + ":" + name) != approved:
            raise ValueError("Qualified package changed: " + name)
    return rows


def check_boards(home, worker_alive):
    """Read actual SQLite state; never initialize, migrate, block or claim."""
    business = home / "kanban/boards/penny-business/kanban.db"
    if not business.is_file():
        raise ValueError("Existing business board missing")
    boards = [business, *sorted(p for p in (home / "kanban/boards").glob("*/kanban.db") if p != business)]
    default = home / "kanban.db"
    if default.exists():
        boards.append(default)
    for path in boards:
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as conn:
            if conn.execute("SELECT 1 FROM tasks WHERE status='running' OR current_run_id IS NOT NULL LIMIT 1").fetchone():
                raise ValueError("Active native claim on " + path.parent.name)
            if path == business:
                count, unsafe = conn.execute("SELECT count(*), sum(status NOT IN ('blocked','done','archived')) FROM tasks").fetchone()
                if not count or unsafe:
                    raise ValueError("Business board is not held")
            for pid, fingerprint in conn.execute("SELECT worker_pid,worker_started_at FROM task_runs WHERE worker_pid IS NOT NULL"):
                if worker_alive(pid, fingerprint):
                    raise ValueError("Existing worker has not exited")


def lifecycle(live, home, cli, repo, probe, bundle, backup, revision, *, owner_alert=None):
    # Import only pinned installed native helpers, not a second scheduler.
    sys.path.insert(0, str(live))
    from hermes_cli.gateway import find_gateway_pids
    from hermes_cli.kanban_db_dispatch import _worker_alive
    def pids():
        return set(find_gateway_pids(all_profiles=True))
    def service(action):
        subprocess.run([str(cli), "-p", "default", "gateway", action],
                       stdin=subprocess.DEVNULL, check=True, timeout=150)
    def await_pids(running):
        for _ in range(40):
            found = pids()
            if bool(found) == running:
                return found
            time.sleep(0.5)
        raise RuntimeError("Gateway did not reach requested state")

    rows = verified_rows(repo, probe, bundle, live, revision)
    plan = plan_files(live, bundle, rows)
    check_boards(home, _worker_alive)
    if owner_alert is not None:
        # Read-only plan before stopping the existing gateway.
        owner_alert(False)
    if owner_alert is None and all(current == desired for _, current, desired, _ in plan):
        print(json.dumps({"status":"already-installed","commissioned":False}))
        return
    if len(pids()) != 1:
        raise ValueError("Expected exactly one existing host gateway")
    backup.mkdir(mode=0o700)  # Existing backup means reconcile earlier attempt.
    write_atomic(backup / "manifest.json", read_path(bundle, "manifest.json"), 0o600)
    print("Recovery directory:", backup, flush=True)
    stopped = start_attempted = alert_attempted = False
    changed = []
    try:
        service("stop")  # Native live-session refusal; no --force/--interrupt.
        await_pids(False)
        stopped = True
        check_boards(home, _worker_alive)
        plan = plan_files(live, bundle, rows)
        changed = install_files(live, plan, backup)
        write_atomic(backup / "installed", b"source bytes verified\n", 0o600)
        if owner_alert is not None:
            # A new interpreter loads the exact newly installed source.
            # Once notifier/subscriptions may have changed, do not roll back
            # runtime modules independently of the restricted notifier.
            alert_attempted = True
            owner_alert(True)
        # Never import partially updated modules into this old process.
        start_attempted = True
        service("start")
        found = await_pids(True)
        print(json.dumps({"status":"installed-held","files":len(plan),
                          "gateway_pids":sorted(found),"commissioned":False}))
    except Exception:
        logger.exception("Held maintenance failed")
        if stopped and not start_attempted and not alert_attempted and not pids():
            # install_files restores its own partial failures. Only a returned
            # changed list may need restoration after a later failure.
            restore_files(live, changed)
            # Do not auto-restart after an uncertain rollback or source error.
            logger.error("Gateway held stopped; original source recovery required/retained")
        elif alert_attempted and not start_attempted and not pids():
            logger.error("Gateway held stopped; reconcile owner route and retained runtime together")
        else:
            logger.error("Service outcome uncertain; do not repeat installation")
        raise


if __name__ == "__main__":
    os.umask(0o077)
    logging.basicConfig(level=logging.INFO)
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("repo","probe","bundle","backup"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--owner-alert-recipient", help="Explicit existing owner email home")
    parser.add_argument("--owner-alert-task", help="Explicit task, including an already-done card")
    args = parser.parse_args()
    try:
        if sys.platform != "darwin":
            raise ValueError("MacBook owner maintenance only")
        home = Path.home() / ".hermes"
        live = home / "hermes-agent"
        cli = Path.home() / ".local/bin/hermes"
        if not cli.is_file() or live.resolve(strict=True) != live:
            raise ValueError("Expected existing runtime paths")
        if bool(args.owner_alert_recipient) != bool(args.owner_alert_task):
            raise ValueError("Both owner alert recipient and task are required")
        from bound_owner_alert_step import make_step
        alert = (make_step(args.repo.resolve(strict=True), args.backup.absolute(),
                           args.owner_alert_recipient, args.owner_alert_task)
                 if args.owner_alert_recipient else None)
        lifecycle(live, home, cli, args.repo.resolve(strict=True),
                  args.probe.resolve(strict=True), args.bundle.resolve(strict=True),
                  args.backup.absolute(), args.revision, owner_alert=alert)
    except Exception:
        logger.exception("Installation stopped; no task releases authorized")
        sys.exit(1)
