"""Install only the qualified producer guidance delta while native boards are held."""
import argparse
from hashlib import sha1
import logging
import os
from pathlib import Path
import subprocess
import sys
from tempfile import mkdtemp
from time import sleep

from bound_install_files import install_files, read_path
from install_bound_held import check_boards

LOG = logging.getLogger(__name__)
NAME = "penny/qc/producer_contract_context.py"
BEFORE = "6d6b029a02bbbffc656e153d170ecfa5c098112e"
PRIOR_GUIDANCE = "2bcc3cea75c662e8c717f7721d050ca280c4f568"
LAST_GUIDANCE = "714341923f581e95975438a7f996aa47a0cfd304"
AFTER = "0e99066638f8a54324c58772b4a1733c1ed967ed"


def blob(raw):
    return sha1(b"blob %d\0" % len(raw) + raw).hexdigest()


def plan(live, source):
    """Accept exactly the previously deployed source or the qualified delta."""
    desired = read_path(source, NAME)
    current = read_path(live, NAME)
    if desired is None or blob(desired) != AFTER:
        raise ValueError("Unexpected qualified guidance bytes")
    if current is None or blob(current) not in (BEFORE, PRIOR_GUIDANCE, LAST_GUIDANCE, AFTER):
        raise ValueError("Unexpected installed guidance; reconcile before replacing")
    compile(desired, NAME, "exec")
    # Confirm the existing trusted native entry points are present. This is
    # source evidence, not a claim of worker tool availability.
    handler = read_path(live, "tools/kanban_tools.py")
    schema = read_path(live, "tools/kanban_tools_schemas.py")
    gateway = read_path(live, "gateway/session_kanban.py")
    if not (handler and b"kanban_request_review" in handler
            and b"submit_bound_producer" in handler
            and schema and b"kanban_request_review" in schema
            and gateway and b"bound_production_context" in gateway):
        raise ValueError("Existing native review route not established")
    return [(NAME, current, desired, (live / NAME).stat().st_mode & 0o777)]


def install(source):
    if sys.platform != "darwin":
        raise ValueError("MacBook owner maintenance only")
    home = Path.home() / ".hermes"
    live = (home / "hermes-agent").resolve(strict=True)
    cli = Path.home() / ".local/bin/hermes"
    if live != home / "hermes-agent" or not cli.is_file():
        raise ValueError("Unexpected runtime path")
    selected = plan(live, source)
    sys.path.insert(0, str(live))
    from hermes_cli.gateway import find_gateway_pids
    from hermes_cli.kanban_db_dispatch import _worker_alive

    def pids():
        return set(find_gateway_pids(all_profiles=True))

    def gateway(action):
        subprocess.run([str(cli), "-p", "default", "gateway", action],
                       stdin=subprocess.DEVNULL, check=True, timeout=150)
        expected = 0 if action == "stop" else 1
        for _ in range(40):
            if len(pids()) == expected:
                return
            sleep(0.5)
        raise RuntimeError("Gateway did not reach requested state")

    check_boards(home, _worker_alive)
    if len(pids()) != 1:
        raise ValueError("Expected one existing host gateway")
    if selected[0][1] == selected[0][2]:
        LOG.info("Guidance already installed; no restart")
        return
    backup = Path(mkdtemp(prefix="penny-producer-guidance.", dir=Path.home()))
    LOG.info("Maintenance backup: %s", backup)
    try:
        gateway("stop")
        check_boards(home, _worker_alive)
        if pids() or plan(live, source) != selected:
            raise ValueError("Gateway or source changed during maintenance")
        install_files(live, selected, backup)
        gateway("start")
        if blob(read_path(live, NAME)) != AFTER:
            raise ValueError("Installed guidance readback mismatch")
        LOG.info("Guidance installed; gateway running; no task released")
    except Exception:
        LOG.exception("Maintenance stopped; reconcile gateway and backup before retry")
        raise


if __name__ == "__main__":
    os.umask(0o077)
    logging.basicConfig(level=logging.INFO)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    args = parser.parse_args()
    try:
        install(args.source.resolve(strict=True))
    except Exception:
        LOG.exception("Producer guidance deployment refused")
        raise SystemExit(1)
