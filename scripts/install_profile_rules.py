"""Owner-authorized MacBook producer or reviewer-orchestrator identity update.

All business cards must stay held. Known qualification-only QC migration
requires explicit replacement, not contradictory appended rules.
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
from profile_rules import digest, read_soul, REPLACE_QC

logger=logging.getLogger(__name__)


def apply_candidate(repo,revision,profile,bundle,approved_after,hermes_source,*,
                    idle,verify=verify_live,role="penny",reviewer_orchestrator=False,
                    replace_qualified_qc=False):
    """Exact approved candidate or no write. Preserve original on verify failure."""
    try:
        if (role not in ("penny","qc") or profile.name!=role
                or os.environ.get("HERMES_HOME")!=str(profile)
                or type(reviewer_orchestrator) is not bool
                or reviewer_orchestrator!=(role=="qc")):
            raise ValueError("Explicit matching MacBook producer/orchestrator required")
        original,expected,row=verified_bundle(repo,revision,role,profile,bundle)
        # A qualification-only SOUL must be reconciled separately, not
        # promoted by appending a conflicting managed production block.
        migration = row.get("migration") == REPLACE_QC
        if type(replace_qualified_qc) is not bool or migration != replace_qualified_qc:
            raise ValueError("Explicit matching qualification migration approval required")
        if role=="qc" and not migration and (b"controlled qualification only" in original.lower()
                          or b"you have no production approval authority" in original.lower()):
            raise ValueError("Qualification-only QC identity; reconcile separately")
        if digest(expected)!=approved_after:
            raise ValueError("Owner-reviewed candidate digest required")
        idle()
        current=read_soul(profile)
        if current==expected:
            return verify(repo,revision,role,profile,bundle,hermes_source)
        if current!=original:
            raise ValueError("Live identity differs from staged original")
        target=profile/"SOUL.md"
        mode=stat.S_IMODE(target.stat().st_mode)
        try:
            idle()
            if read_soul(profile)!=original:
                raise ValueError("Live identity changed before installation")
            write_atomic(target,expected,mode)
            result=verify(repo,revision,role,profile,bundle,hermes_source)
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
                logger.warning("Original %s identity restored after failed verification",role)
            elif actual!=original:
                logger.error("Foreign identity change; preserve for owner reconciliation")
            raise
    except Exception as exc:
        logger.warning("Held role identity installation stopped (%s)",type(exc).__name__)
        raise


def main():
    os.umask(0o077)
    logging.basicConfig(level=logging.INFO)
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("repo","bundle"):
        parser.add_argument("--"+name,required=True,type=Path)
    parser.add_argument("--revision",required=True)
    parser.add_argument("--approved-after",required=True)
    parser.add_argument("--role",choices=("penny","qc"),default="penny")
    parser.add_argument("--replace-qualified-qc",action="store_true")
    parser.add_argument("--reviewer-orchestrator",action="store_true",
                        help="Confirm qc is the native reviewer, not the narrow exam identity")
    args=parser.parse_args()
    try:
        if sys.platform!="darwin":
            raise ValueError("MacBook owner maintenance only")
        home=Path.home()/".hermes"
        profile=home/"profiles"/args.role
        source=home/"hermes-agent"
        if os.environ.get("HERMES_HOME")!=str(profile):
            raise ValueError("Set HERMES_HOME to the explicit selected profile")
        sys.path.insert(0,str(source))
        from hermes_cli.kanban_db_dispatch import _worker_alive
        result=apply_candidate(args.repo,args.revision,profile,args.bundle,
            args.approved_after,source,idle=lambda:check_boards(home,_worker_alive),
            role=args.role,reviewer_orchestrator=args.reviewer_orchestrator,
            replace_qualified_qc=args.replace_qualified_qc)
        print(json.dumps(result,sort_keys=True))
        return 0
    except Exception as exc:
        logger.error("No task release authorized (%s)",type(exc).__name__)
        return 1


if __name__=="__main__":
    raise SystemExit(main())
