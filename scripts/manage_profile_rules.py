"""Owner-side role instruction staging and verification. No automatic live writes."""
import argparse
import json
import logging
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from profile_rules import ROLES, approved_block, compose, digest, read_soul, verify_loaded
from bound_install_files import write_atomic

logger = logging.getLogger(__name__)
PIN = "a6d60eda2aa6d0bf59189a79647ca8e35600a141"


def stage(repo,revision,role,profile,destination,expected_before):
    """Private candidate, exact original backup and hash manifest; no profile edit."""
    try:
        if profile.name!=role or not destination.is_absolute() or destination.exists():
            raise ValueError("Explicit matching profile and unused destination required")
        if destination.parent.resolve(strict=True)!=destination.parent:
            raise ValueError("Noncanonical staging destination")
        if destination.is_relative_to(profile) or profile.is_relative_to(destination):
            raise ValueError("Keep staged identity outside live profile")
        original=read_soul(profile)
        if digest(original)!=expected_before:
            raise ValueError("Existing identity changed; review before staging")
        block, docs=approved_block(repo,revision,role)
        candidate=compose(original,block,role)
        row={"schema":"penny.profile-rules-stage/v1","revision":revision,"role":role,
             "profile":str(profile),"before_sha256":digest(original),
             "after_sha256":digest(candidate),"documents":docs,
             "installed":False,"effective_prompt_verified":False}
        with tempfile.TemporaryDirectory(dir=destination.parent) as work:
            root=Path(work).resolve()/"bundle"
            root.mkdir(mode=0o700)
            for name,raw in (("original.md",original),("SOUL.md",candidate),
                             ("manifest.json",json.dumps(row,sort_keys=True).encode()+b"\n")):
                write_atomic(root/name,raw,0o600)
            if destination.exists() or destination.is_symlink():
                raise ValueError("Staging destination appeared")
            root.rename(destination)
        return row
    except Exception as exc:
        logger.warning("Role instruction staging stopped (%s)",type(exc).__name__)
        raise


def verify_live(repo,revision,role,profile,bundle,hermes_source):
    """Use the pinned native loader, not model prose or a filename check."""
    try:
        if profile.name!=role or os.environ.get("HERMES_HOME")!=str(profile):
            raise ValueError("Run verifier with explicit matching HERMES_HOME")
        if hermes_source.resolve(strict=True)!=hermes_source:
            raise ValueError("Noncanonical Hermes source")
        def git(*args):
            return subprocess.check_output(["git","-C",str(hermes_source),*args])
        if git("rev-parse","HEAD").decode().strip()!=PIN:
            raise ValueError("Hermes loader revision differs; reconcile target source")
        for path in ("agent/prompt_builder.py","agent/system_prompt.py"):
            if (hermes_source/path).read_bytes()!=git("show",PIN+":"+path):
                raise ValueError("Native prompt source differs from reviewed revision")
        manifest=json.loads((bundle/"manifest.json").read_bytes())
        original=(bundle/"original.md").read_bytes()
        block,docs=approved_block(repo,revision,role)
        expected=compose(original,block,role)
        exact={"schema":"penny.profile-rules-stage/v1","revision":revision,"role":role,
               "profile":str(profile),"before_sha256":digest(original),
               "after_sha256":digest(expected),"documents":docs,
               "installed":False,"effective_prompt_verified":False}
        if manifest!=exact or (bundle/"SOUL.md").read_bytes()!=expected:
            raise ValueError("Staged instruction evidence differs")
        if read_soul(profile)!=expected:
            raise ValueError("Live SOUL differs from staged candidate")
        sys.path.insert(0,str(hermes_source))
        from agent import prompt_builder
        if Path(prompt_builder.__file__).resolve()!=hermes_source/"agent/prompt_builder.py":
            raise ValueError("Unexpected native loader import")
        verify_loaded(expected,prompt_builder.load_soul_md(home_override=profile))
        return {"status":"passed","role":role,"revision":revision,
                "soul_sha256":digest(expected),"native_loader_verified":True,
                "full_session_prompt_verified":False,"production_authorized":False}
    except Exception as exc:
        logger.warning("Live role loader verification stopped (%s)",type(exc).__name__)
        raise


def main():
    os.umask(0o077)
    logging.basicConfig(level=logging.INFO)
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode",choices=("stage","verify"))
    parser.add_argument("--repo",required=True,type=Path)
    parser.add_argument("--revision",required=True)
    parser.add_argument("--role",required=True,choices=tuple(ROLES))
    parser.add_argument("--profile",required=True,type=Path)
    parser.add_argument("--bundle",required=True,type=Path)
    parser.add_argument("--expected-before")
    parser.add_argument("--hermes-source",type=Path)
    args=parser.parse_args()
    try:
        if args.mode=="stage":
            row=stage(args.repo,args.revision,args.role,args.profile,args.bundle,args.expected_before)
        else:
            if args.hermes_source is None:
                raise ValueError("Pinned Hermes source required for verification")
            row=verify_live(args.repo,args.revision,args.role,args.profile,args.bundle,args.hermes_source)
        # Only digest/identity evidence, never the identity text.
        print(json.dumps(row,sort_keys=True))
        return 0
    except Exception as exc:
        logger.error("Role instruction operation refused (%s)",type(exc).__name__)
        return 1


if __name__=="__main__":
    raise SystemExit(main())
