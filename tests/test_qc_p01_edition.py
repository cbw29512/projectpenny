"""Synthetic owner-key reconciliation tests. No real answer key in Git."""
from hashlib import sha256
import json
import unittest

from penny.qc.p01_edition import reconcile_answer_key
from penny.qc.p01_scripture_check import EDITION
import test_qc_p01_scripture_check as fixtures


def owner_key(comparison):
    # Synthetic fixture only. Never derive a real owner key from publisher data.
    rows = json.loads(comparison)["results"]
    return json.dumps({"schema":"penny.p01-owner-key/v1", "edition":EDITION,
        "book":"Genesis", "chapter":1, "original_source_sha256":"d"*64,
        "verses":[{"verse":r["verse"],"sha256":r["reference_sha256"]} for r in rows]}).encode()


class EditionTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixtures.P01Tests()
        self.fixture.setUp()
        self.key = owner_key(self.fixture.ref)

    def reconcile(self, key=None, digest=None):
        raw = self.key if key is None else key
        return reconcile_answer_key(raw, key_sha256=digest or sha256(raw).hexdigest(),
            comparison=self.fixture.ref, comparison_sha256=self.fixture.ref_digest)

    def test_exact_independent_key(self):
        result = self.reconcile()
        self.assertEqual(result["matched_verses"], 31)
        self.assertFalse(result["production_authorized"])
        self.assertNotIn("verses", result)

    def test_reference_disagreement_is_not_producer_defect(self):
        row = json.loads(self.key)
        row["verses"][2]["sha256"] = "0"*64
        with self.assertRaisesRegex(ValueError, "verses: 3"):
            self.reconcile(json.dumps(row).encode())

    def test_wrong_edition_or_incomplete_key_refused(self):
        for changes in ({"edition":"other"}, {"verses":[]}, {"chapter":True}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.reconcile(json.dumps(dict(json.loads(self.key), **changes)).encode())

    def test_unapproved_key_bytes_refused(self):
        with self.assertRaisesRegex(ValueError, "bytes differ"):
            self.reconcile(digest="0"*64)

    def test_corrupt_publisher_reference_refused(self):
        self.fixture.ref += b" "
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            self.reconcile()
