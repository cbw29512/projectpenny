"""Validate owner-adjudicated representative cases outside the public benchmark."""
from hashlib import sha256
from pathlib import Path
import logging

from penny.qc.common import exact_object, text, canonical_sha256
from penny.qc.ollama_transport import strict_json
from penny.qc.semantic_adapter import schema_for_lines, INDEXED_SCHEMA, prepare_inspection
from penny.qc.semantic_exam_cases import Case
from penny.qc.semantic_exam_suites import SUITES, select_fixtures

logger = logging.getLogger(__name__)
MAX_BYTES = 512 * 1024
DOMAINS = ("bible-puzzles", "coloring-books", "animation", "comics", "dnd")
STATUSES = ("satisfied", "violated", "blocked")


def load_cases(path, expected_sha256, config):
    """Freeze the private answer key before inference; never send labels to Ollama."""
    try:
        with Path(path).open("rb") as stream:
            raw = stream.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES or sha256(raw).hexdigest() != expected_sha256:
            raise ValueError("Private case set differs from independently reviewed bytes")
        packet = exact_object(strict_json(raw), ("schema", "adjudicator", "cases"),
                              "private acceptance packet")
        if packet["schema"] != "penny.qc-private-acceptance/v1":
            raise ValueError("Unexpected private case schema")
        text(packet["adjudicator"], "adjudicator reference", 160)
        rows = packet["cases"]
        if type(rows) is not list or not 12 <= len(rows) <= 60:
            raise ValueError("Require 12–60 independently adjudicated cases")
        public = {(c.criterion, c.artifact) for suite in SUITES for c in select_fixtures(suite)}
        identities, evidence, cases = set(), set(), []
        for row in rows:
            exact_object(row, ("case_id", "domain", "criterion", "artifact",
                               "status", "line", "source_ref"), "private case")
            cid = text(row["case_id"], "case ID", 80)
            text(row["source_ref"], "source revision reference", 240)
            criterion = text(row["criterion"], "criterion", 4000)
            artifact = row["artifact"]
            status, number = row["status"], row["line"]
            if row["domain"] not in DOMAINS or status not in STATUSES:
                raise ValueError("Unknown project domain or outcome")
            if type(artifact) is not str or len(artifact.encode("utf-8")) > config.max_prompt_bytes:
                raise ValueError("Invalid private artifact byte budget")
            # Preflight the full prompt, not merely the raw artifact length.
            prepare_inspection(config, criterion, artifact.encode("utf-8"))
            pair = (criterion, artifact)
            if cid in identities or pair in evidence or pair in public:
                raise ValueError("Duplicate or public diagnostic case")
            identities.add(cid)
            evidence.add(pair)
            lines = artifact.splitlines()
            if status == "blocked":
                if number is not None:
                    raise ValueError("Blocked case must have no evidence line")
            elif type(number) is not int or not 1 <= number <= len(lines) or not lines[number-1].strip():
                raise ValueError("Expected evidence must select an exact nonblank line")
            cases.append(Case(cid, row["domain"], criterion, artifact, status, number,
                              status != "satisfied"))
        if any(sum(c.status == status for c in cases) < 3 for status in STATUSES):
            raise ValueError("Require at least three cases per expected outcome")
        if len({c.category for c in cases}) < 2:
            raise ValueError("Require at least two product domains")
        if sum(schema_for_lines(c.artifact.splitlines()) == INDEXED_SCHEMA for c in cases) < 2:
            raise ValueError("Require two larger artifacts using indexed evidence schema")
        return tuple(cases), canonical_sha256(packet)
    except Exception as exc:
        logger.warning("Private case packet rejected (%s)", type(exc).__name__)
        raise
