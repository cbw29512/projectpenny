"""Validate the owner-staged identity bundle against exact approved source."""
import json
import logging
import os
from pathlib import Path
import stat

from profile_rules import approved_block, compose_candidate, digest, MAX_CHARS, REPLACE_QC

logger=logging.getLogger(__name__)


def private_bytes(root,name,limit):
    try:
        if (not root.is_absolute() or root.resolve(strict=True)!=root
                or not root.is_dir() or root.stat().st_uid!=os.getuid()
                or root.stat().st_mode & 0o077):
            raise ValueError("Unsafe private identity bundle")
        fd=os.open(root/name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
        with os.fdopen(fd,"rb") as stream:
            before=os.fstat(stream.fileno())
            if (not stat.S_ISREG(before.st_mode) or before.st_uid!=os.getuid()
                    or before.st_mode & 0o077 or before.st_nlink!=1 or before.st_size>limit):
                raise ValueError("Unsafe staged identity file")
            raw=stream.read(limit+1)
            after=os.fstat(stream.fileno())
            if (len(raw)!=before.st_size or len(raw)>limit or
                    (before.st_size,before.st_mtime_ns,before.st_ctime_ns)!=
                    (after.st_size,after.st_mtime_ns,after.st_ctime_ns)):
                raise ValueError("Staged identity changed during read")
            return raw
    except Exception as exc:
        logger.warning("Private identity bundle read refused (%s)",type(exc).__name__)
        raise


def verified_bundle(repo,revision,role,profile,bundle):
    try:
        if (profile.name!=role or profile.resolve(strict=True)!=profile
                or bundle.is_relative_to(profile) or profile.is_relative_to(bundle)):
            raise ValueError("Foreign or overlapping staged profile")
        manifest=json.loads(private_bytes(bundle,"manifest.json",16384))
        original=private_bytes(bundle,"original.md",4*MAX_CHARS)
        block,docs=approved_block(repo,revision,role)
        mode = REPLACE_QC if manifest.get("schema") == "penny.profile-rules-stage/v2" else "preserve"
        expected=compose_candidate(original,block,role,mode)
        exact={"schema":"penny.profile-rules-stage/v1","revision":revision,"role":role,
               "profile":str(profile),"before_sha256":digest(original),
               "after_sha256":digest(expected),"documents":docs,
               "installed":False,"effective_prompt_verified":False}
        if mode == REPLACE_QC:
            exact.update(schema="penny.profile-rules-stage/v2", migration=mode)
        if manifest!=exact or private_bytes(bundle,"SOUL.md",4*MAX_CHARS)!=expected:
            raise ValueError("Staged instruction evidence differs")
        return original,expected,exact
    except Exception as exc:
        logger.warning("Staged identity verification stopped (%s)",type(exc).__name__)
        raise
