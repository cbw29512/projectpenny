"""Compile one revision-bound managed role block without changing SOUL identity."""
from hashlib import sha256
import logging
from pathlib import Path
import re
import subprocess

logger = logging.getLogger(__name__)
BEGIN = b"<!-- PENNY MANAGED RULES BEGIN -->"
END = b"<!-- PENNY MANAGED RULES END -->"
MAX_CHARS = 20000  # Conservative floor of pinned Hermes context-file cap.
ROLES = {
    "penny": ("PENNY_OPERATING_RULES.md", "STANDARDS.md"),
    "qc": ("NUCBOX_QC_OPERATING_RULES.md", "STANDARDS.md"),
    "penny-research": ("RESEARCH.md",),
}


def digest(raw):
    return sha256(raw).hexdigest()


def approved_block(repo, revision, role):
    """Load only exact tracked role documents; never traverse Markdown links."""
    try:
        if role not in ROLES or not re.fullmatch(r"[a-f0-9]{40}", revision):
            raise ValueError("Exact revision and supported role required")
        head = subprocess.check_output(["git","-C",str(repo),"rev-parse",
                                        revision+"^{commit}"]).decode().strip()
        if head != revision:
            raise ValueError("Role source revision differs")
        docs, sections = {}, []
        for name in ROLES[role]:
            path = "docs/profiles/" + name
            raw = subprocess.check_output(["git","-C",str(repo),"show",revision+":"+path])
            if not raw or BEGIN in raw or END in raw:
                raise ValueError("Invalid managed instruction source")
            raw.decode("utf-8", errors="strict")
            docs[path] = digest(raw)
            sections.append(raw.rstrip(b"\n"))
        # Include essential standards literally; links are not prompt includes.
        header = f"Managed role: {role}\nSource revision: {revision}\n".encode("ascii")
        block = b"\n\n".join([BEGIN, header.rstrip(), *sections, END])
        return block, docs
    except Exception as exc:
        logger.warning("Role instruction compilation refused (%s)", type(exc).__name__)
        raise


def compose(original, block, role):
    """Replace exactly one same-role block; retain all other identity bytes."""
    try:
        if role not in ROLES or not original.strip():
            raise ValueError("Existing profile identity required")
        original.decode("utf-8", errors="strict")
        if not block.startswith(BEGIN+b"\n\n") or not block.endswith(END):
            raise ValueError("Malformed managed block")
        role_line = b"Managed role: "+role.encode("ascii")+b"\n"
        if block.count(role_line)!=1:
            raise ValueError("Managed block role mismatch")
        counts = (original.count(BEGIN), original.count(END))
        if counts == (0,0):
            updated = original+b"\n\n"+block+b"\n"
        elif counts == (1,1):
            start, finish = original.index(BEGIN), original.index(END)
            if finish <= start or role_line not in original[start:finish]:
                raise ValueError("Existing block is foreign or malformed")
            updated = original[:start]+block+original[finish+len(END):]
        else:
            raise ValueError("Duplicate or incomplete managed blocks")
        if len(updated.decode("utf-8")) > MAX_CHARS:
            raise ValueError("Instruction budget exceeded; reconcile identity before installing")
        return updated
    except Exception as exc:
        logger.warning("Managed identity composition refused (%s)",type(exc).__name__)
        raise


# Exact owner-observed MacBook qualification-only identity, not a general
# permission to replace identities. The original is retained in the bundle.
QUALIFICATION_QC_SHA256 = "7b539ccc2c66672a746b013ed903067e0049bb8848f972f9f3c3c8c43ae984bb"
REPLACE_QC = "replace-qualified-qc"


def compose_candidate(original, block, role, mode="preserve"):
    """Explicit migration of the known narrow QC identity only."""
    try:
        if mode == "preserve":
            return compose(original, block, role)
        if (mode != REPLACE_QC or role != "qc"
                or digest(original) != QUALIFICATION_QC_SHA256
                or b"controlled qualification only" not in original.lower()
                or b"you have no production approval authority" not in original.lower()
                or BEGIN in original or END in original):
            raise ValueError("Unknown qualification identity; preserve for reconciliation")
        # The original semantic identity remains in original.md. The native
        # orchestrator must never treat its own prose as an acceptance receipt.
        base = (b"# Independent QC - native reviewer orchestrator\n\n"
                b"Use only the authenticated native review lane and validated evidence. "
                b"No model self-approval, production release, or task transition "
                b"outside the trusted runtime. The narrow semantic inspector "
                b"remains separately qualified by its own exact protocol.\n")
        return compose(base, block, role)
    except Exception as exc:
        logger.warning("Profile migration refused (%s)", type(exc).__name__)
        raise


def read_soul(profile):
    try:
        profile=Path(profile)
        path=profile/"SOUL.md"
        if (not profile.is_absolute() or profile.resolve(strict=True)!=profile
                or path.resolve(strict=True)!=path or not path.is_file()
                or path.stat().st_nlink!=1 or path.stat().st_size>4*MAX_CHARS):
            raise ValueError("Unsafe or oversized profile identity")
        return path.read_bytes()
    except Exception as exc:
        logger.warning("Profile identity read refused (%s)",type(exc).__name__)
        raise


def verify_loaded(expected, loaded):
    """Refuse missing, altered or truncated native-loader output."""
    try:
        if type(loaded) is not str or loaded!=expected.decode("utf-8").strip():
            raise ValueError("Hermes did not load the exact complete approved identity")
    except Exception as exc:
        logger.warning("Effective identity verification refused (%s)",type(exc).__name__)
        raise
