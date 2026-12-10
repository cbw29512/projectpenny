"""Compile exact, approved Markdown producer excerpts into existing policy data.

Operator-side only. No model-selected paths, Git network operations, policy
publication, or new task state. A candidate still requires owner approval.
"""
from hashlib import sha256
import logging
import re
import subprocess

from penny.qc.production_reference_context import SCHEMA, MAX_BYTES, parse_reference_context

logger = logging.getLogger(__name__)
FAMILIES = {
    "web": "WEB_APPLICATIONS.md",
    "printables": "PRINTABLES_AND_COLORING_BOOKS.md",
    "bible": "BIBLE_PUZZLES.md",
    "animation": "ANIMATION_AND_STORY.md",
    "dnd": "DND_AND_DUNGEON_COURT.md",
    "youtube": "FACELESS_YOUTUBE.md",
    "general": "GENERAL_PRODUCT.md",
}


def producer_section(raw):
    """Extract only the exact Penny section; exclude independent QC guidance."""
    try:
        if type(raw) is not bytes or not 0 < len(raw) <= 32768:
            raise ValueError("Invalid playbook size")
        doc = raw.decode("utf-8", errors="strict")
        lines = doc.splitlines(keepends=True)
        starts = [i for i, line in enumerate(lines) if line.rstrip("\r\n") == "## Penny"]
        if len(starts) != 1:
            raise ValueError("Expected unique Penny section")
        start = starts[0]
        ends = [i for i in range(start+1, len(lines)) if lines[i].startswith("## ")]
        if not ends or lines[ends[0]].rstrip("\r\n") != "## QC":
            raise ValueError("Expected distinct QC section")
        if sum(line.rstrip("\r\n") == "## QC" for line in lines) != 1:
            raise ValueError("Expected unique QC section")
        excerpt = "".join(lines[start+1:ends[0]]).strip()
        if not excerpt:
            raise ValueError("Empty Penny section")
        return excerpt
    except Exception as exc:
        logger.warning("Producer playbook extraction refused (%s)", type(exc).__name__)
        raise


def compile_references(repo, revision, families, *, task_id, contract_id,
                       contract_version, max_context_bytes=MAX_BYTES):
    """Use only explicit operator-selected families at a full Git commit."""
    try:
        if type(revision) is not str or not re.fullmatch(r"[0-9a-f]{40}", revision):
            raise ValueError("Exact playbook source revision required")
        if (type(families) not in (list, tuple) or not 1 <= len(families) <= 4
                or any(type(f) is not str or f not in FAMILIES for f in families)
                or len(set(families)) != len(families)):
            raise ValueError("Explicit unique approved playbook families required")
        def git(*args):
            return subprocess.check_output(["git", "-C", str(repo), *args], timeout=10)
        if git("rev-parse", revision+"^{commit}").decode().strip() != revision:
            raise ValueError("Playbook source revision differs")
        references = []
        for family in families:
            path = "docs/profiles/playbooks/"+FAMILIES[family]
            raw = git("show", revision+":"+path)
            excerpt = producer_section(raw)
            references.append({"reference_id": "playbook:"+family,
                "source_version": revision, "sha256": sha256(excerpt.encode()).hexdigest(),
                "content": excerpt})
        row = {"schema": SCHEMA, "task_id": task_id, "contract_id": contract_id,
               "contract_version": contract_version, "max_context_bytes": max_context_bytes,
               "references": references}
        parse_reference_context(row, task_id=task_id, contract_id=contract_id,
                                contract_version=contract_version)
        return row
    except Exception as exc:
        logger.warning("Playbook reference compilation refused (%s)", type(exc).__name__)
        raise
