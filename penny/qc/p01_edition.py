"""Reconcile an independently supplied owner answer key with publisher evidence.

The normalized owner key is an explicit new input contract, not an assumed
format of an existing crossword file. The owner/trusted importer must approve
its provenance and digest independently of Penny. This module never fetches,
generates or approves the key, or changes a task.
"""
from hashlib import sha256
import logging

from .common import digest, exact_object
from .ollama_transport import strict_json
from .p01_scripture_check import EDITION, MAX_BYTES, verify_reference

logger = logging.getLogger(__name__)
EDITION_CHECK_ID = "p01-edition-reconciliation"
LIVE_P01_TASK = "t_15b3dc44"
LIVE_P01_PATHS = frozenset({
    "scripture/genesis-01.json", "scripture/source-manifest.json",
    "scripts/test_p01_source.py", "reports/P01-verification.md",
})


def reconcile_answer_key(key, *, key_sha256, comparison, comparison_sha256):
    """Require all 31 ordered owner verse digests to match independent evidence.

    The approved key is a JSON object with schema, edition, book, chapter,
    original_source_sha256, and ordered verses (verse, sha256). Hashes use
    whitespace-only normalization, preserving wording and punctuation.
    A reference disagreement is an owner/reference dependency, not a defect
    Penny can fix by changing the candidate. Do not expose the private hashes.
    """
    try:
        digest(key_sha256, "approved owner key digest")
        if (type(key) is not bytes or not 0 < len(key) <= MAX_BYTES
                or sha256(key).hexdigest() != key_sha256):
            raise ValueError("Approved owner answer key bytes differ")
        if type(comparison) is not bytes or not 0 < len(comparison) <= MAX_BYTES:
            raise ValueError("Invalid independent publisher comparison")
        expected = verify_reference(comparison, comparison_sha256)
        row = exact_object(strict_json(key),
            ("schema", "edition", "book", "chapter", "original_source_sha256", "verses"),
            "owner answer key")
        if (row["schema"] != "penny.p01-owner-key/v1" or row["edition"] != EDITION
                or row["book"] != "Genesis" or type(row["chapter"]) is not int
                or row["chapter"] != 1):
            raise ValueError("Owner key edition or chapter is unreconciled")
        digest(row["original_source_sha256"], "owner key original source digest")
        verses = row["verses"]
        if type(verses) is not list or len(verses) != 31:
            raise ValueError("Owner key must contain exactly 31 verses")
        mismatches = []
        for n, verse in enumerate(verses, 1):
            exact_object(verse, ("verse", "sha256"), "owner key verse")
            if type(verse["verse"]) is not int or verse["verse"] != n:
                raise ValueError("Owner key numbering or sequence differs")
            if digest(verse["sha256"], "owner verse digest") != expected[n]:
                mismatches.append(n)
        if mismatches:
            raise ValueError("Owner/publisher reference disagreement at verses: "
                             + ", ".join(map(str, mismatches)))
        return {"schema": "penny.p01-edition-check/v1", "status": "passed",
                "edition": EDITION, "matched_verses": 31,
                "owner_key_sha256": key_sha256,
                "original_source_sha256": row["original_source_sha256"],
                "reference_sha256": comparison_sha256, "findings": [],
                "production_authorized": False}
    except Exception as exc:
        logger.warning("P01 edition reconciliation refused (%s)", type(exc).__name__)
        raise
