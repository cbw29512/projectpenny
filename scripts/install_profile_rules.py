"""Owner-authorized Penny identity update; all business cards must stay held.

Only the MacBook producer profile is supported. Never overwrite the narrow QC
qualification identity or assume a different host's Hermes revision.
"""
import argparse
import json
import logging
import os
from pathlib import Path
import stat
import sys

from bound_install_files import write_atomic
from install_bound_held import check_boards
from manage_profile_rules import verify_live
from profile_rule_bundle import verified_bundle
from profile_rules import digest, read_soul

logger=logging.getLogger(__name__)


def apply_candidate(repo,revision,profile,bundle,approved_after,hermes_source,*,idle,verify=verify_live):
    """Exact approved candidate or no write. Preserve original on verify failure."""
    try:
        if profile.name!="penny" or os.environ.get("HERMES_HOME")!=str(profile):
            raise ValueError("Explicit MacBook Penny profile required")
        original,expected,row=verified_bundle(repo,revision,"penny",profile,bundle)
        if digest(expected)!=approved_after:
            raise ValueError("Owner-reviewed candidate digest required")
        idle()
        current=read_soul(profile)
        if current==expected:
            return verify(repo,revision,"penny",profile,bundle,hermes_source)
        if current!=original:
            raise ValueError("Live identity differs from staged original")
        target=profile/"SOUL.md"
        mode=stat.S_IMODE(target.stat().st_mode)
        try:
            idle()
            if read_soul(profile)!=original:
                raise ValueError("Live identity changed before installation")
            write_atomic(target,expected,mode)
            result=verify(repo,revision,"penny",profile,bundle,hermes_source)
            idle()
            return {**result,"installed":True,"previous_sha256":row["before_sha256"]}
        except Exception:
            # The staged original is the retained backup. Never overwrite
            # unrelated concurrent changes or claim rollback without a readback.
            actual=read_soul(profile)
            if actual==expected:
                write_atomic(target,original,mode)
                if read_soul(profile)!=original:
                    raise RuntimeError("Original identity restoration unverified")
                logger.warning("Original Penny identity restored after failed verification")
            elif actual!=original:
                logger.error("Foreign identity change; preserve for owner reconciliation")
            raise
    except Exception as exc:
        logger.warning("Held Penny identity installation stopped (%s)",type(exc).__name__)
        raise


def main():
    os.umask(0o077)
    logging.basicConfig(level=logging.INFO)
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("repo","bundle"):
        parser.add_argument("--"+name,required=True,type=Path)
    parser.add_argument("--revision",required=True)
    parser.add_argument("--approved-after",required=True)
    args=parser.parse_args()
    try:
        if sys.platform!="darwin":
            raise ValueError("MacBook owner maintenance only")
        home=Path.home()/".hermes"
        profile=home/"profiles/penny"
        source=home/"hermes-agent"
        if os.environ.get("HERMES_HOME")!=str(profile):
            raise ValueError("Set HERMES_HOME to the explicit Penny profile")
        sys.path.insert(0,str(source))
        from hermes_cli.kanban_db_dispatch import _worker_alive
        result=apply_candidate(args.repo,args.revision,profile,args.bundle,
            args.approved_after,source,idle=lambda:check_boards(home,_worker_alive))
        print(json.dumps(result,sort_keys=True))
        return 0
    except Exception as exc:
        logger.error("No task release authorized (%s)",type(exc).__name__)
        return 1


if __name__=="__main__":
    raise SystemExit(main())
