"""Owner-only held P01 policy installation using existing native maintenance.

Default is read-only preflight. Explicit --apply stops the existing gateway,
publishes the independently approved candidate using the existing installer,
and restarts only on verified success. Never releases a card.
"""
import argparse
import logging
import os
from pathlib import Path
import subprocess
import sys
from time import sleep

from install_bound_held import check_boards
from bound_package_inventory import package_paths

logger = logging.getLogger(__name__)
TASK = "t_15b3dc44"
INSTALLED_REV = "30f3ecac3d826d11566d499fc5369c289c36336a"


def held_publication(*, plan, publish, check, pids, service, wait):
    """Reuse the installer and native scheduler, preserving the held board."""
    try:
        plan()
        check()
        if len(pids()) != 1:
            raise ValueError("Expected exactly one existing gateway")
        service("stop")
        wait(False)
        check()
        publish()
        check()
        if pids():
            raise ValueError("Gateway restarted during publication")
        service("start")
        wait(True)
        if len(pids()) != 1:
            raise ValueError("Unexpected gateway count after publication")
    except Exception:
        # If the service is stopped after an uncertain publication, keep it
        # stopped and retain the immutable records for exact reconciliation.
        logger.error("Held publication stopped; reconcile gateway and policy before retry")
        raise


def verify_installed(repo,live):
    """Require the already-qualified installed package, not a new runtime."""
    for name in package_paths(repo,INSTALLED_REV):
        expected = subprocess.check_output(["git","-C",str(repo),"show",
                      INSTALLED_REV+":"+name],timeout=10)
        path = live/name
        if path.resolve(strict=True)!=path or not path.is_file() or path.read_bytes()!=expected:
            raise ValueError("Installed qualified runtime differs: "+name)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate-root",required=True,type=Path)
    parser.add_argument("--expected-sha256",required=True)
    parser.add_argument("--apply",action="store_true")
    args=parser.parse_args()
    try:
        if sys.platform!="darwin":
            raise ValueError("MacBook owner maintenance only")
        os.umask(0o077)
        home=Path.home().resolve(strict=True)
        live=home/".hermes/hermes-agent"
        cli=home/".local/bin/hermes"
        repo=Path(__file__).resolve().parents[1]
        if live.resolve(strict=True)!=live or not cli.is_file():
            raise ValueError("Unexpected native installation")
        verify_installed(repo,live)
        sys.path.insert(0,str(live))
        from hermes_cli.gateway import find_gateway_pids
        from hermes_cli.kanban_db_dispatch import _worker_alive
        command=[sys.executable,"-B",str(repo/"scripts/provision_native_production_policy.py"),
                 "--task-id",TASK,"--candidate-root",str(args.candidate_root),
                 "--expected-sha256",args.expected_sha256]

        def plan():
            subprocess.run(command,check=True,timeout=60)

        def publish():
            subprocess.run(command+["--apply"],check=True,timeout=60)

        def check():
            check_boards(home/".hermes",_worker_alive)

        def pids():
            return set(find_gateway_pids(all_profiles=True))

        def service(action):
            subprocess.run([str(cli),"-p","default","gateway",action],
                           stdin=subprocess.DEVNULL,check=True,timeout=150)

        def wait(running):
            for _ in range(40):
                if bool(pids())==running:
                    return
                sleep(0.5)
            raise RuntimeError("Gateway did not reach requested state")

        if not args.apply:
            plan()
            check()
            print("HELD MAINTENANCE PLAN VALID; NO LIVE CHANGES")
            return 0
        held_publication(plan=plan,publish=publish,check=check,pids=pids,
                         service=service,wait=wait)
        print("P01 POLICY INSTALLED; GATEWAY RUNNING; CARD REMAINS HELD")
        return 0
    except Exception as exc:
        logger.error("P01 held policy maintenance refused (%s)",type(exc).__name__)
        return 1


if __name__=="__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
