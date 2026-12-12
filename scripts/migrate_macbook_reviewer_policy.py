"""Owner-only MacBook migration while the native gateway is stopped."""
import argparse
import logging
import os
from pathlib import Path
import sys

from bound_install_files import write_atomic
from install_bound_held import check_boards

logger = logging.getLogger(__name__)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task-id", required=True)
    args = parser.parse_args()
    try:
        if sys.platform != "darwin":
            raise ValueError("MacBook maintenance only")
        os.umask(0o077)
        home = Path.home().resolve()
        live = home / ".hermes/hermes-agent"
        # Reuse the existing held-install maintenance checks and native helpers.
        if live.resolve(strict=True) != live:
            raise ValueError("Unexpected Hermes installation")
        sys.path.insert(0, str(live))
        from hermes_cli.gateway import find_gateway_pids
        from hermes_cli.kanban_db_dispatch import _worker_alive
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        from penny.qc.reviewer_migration import migrate
        from penny.qc.private_record import open_private_root
        if find_gateway_pids(all_profiles=True):
            raise ValueError("Stop the existing gateway before migration")
        check_boards(home / ".hermes", _worker_alive)
        root = home / ".penny-native"
        reviewer = home / ".penny-reviewer"
        reviewer.mkdir(mode=0o700, exist_ok=True)
        os.close(open_private_root(reviewer))

        def replace(path, raw, mode):
            if find_gateway_pids(all_profiles=True):
                raise ValueError("Gateway restarted during maintenance")
            check_boards(home / ".hermes", _worker_alive)
            write_atomic(path, raw, mode)

        status = migrate(args.task_id, root=root, replace=replace)
        print("Reviewer policy: " + status + "; gateway remains stopped")
        return 0
    except Exception as exc:
        # Never emit policy bytes, token, credential path or exception text.
        logger.error("Reviewer migration stopped (%s)", type(exc).__name__)
        return 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
