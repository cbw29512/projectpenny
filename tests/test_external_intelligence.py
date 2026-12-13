"""Synthetic external intelligence evidence checks; no network or live state."""
from copy import deepcopy
import unittest

from penny.qc.common import canonical_sha256
from penny.runtime.external_intelligence import project_intelligence


class IntelligenceTests(unittest.TestCase):
    def setUp(self):
        self.row = dict(id="i1", task_id="t1", run_id="r1", kind="failure",
                        title="Case study", claim="Reported zero sales",
                        lesson="Validate demand first", level="lead",
                        next_step="Inspect primary report",
                        sources=[dict(url="https://example.com/report",
                                      retrieved_at=10, content_sha256=None)])

    def project(self, rows=None, retrieved=(), reviewed=()):
        return project_intelligence([self.row] if rows is None else rows,
                                    retrieved_receipts=set(retrieved),
                                    reviewed_receipts=set(reviewed), now=20)

    def test_leads_are_not_verified_and_raw_content_not_exported(self):
        result = self.project()
        self.assertEqual(result["counts"], dict(lead=1, source_reported=0, corroborated=0))
        self.assertNotIn("example.com", str(result))
        self.assertNotIn("Validate demand first", str(result))

    def test_reported_requires_exact_retrieval(self):
        self.row["level"] = "source_reported"
        self.row["sources"][0]["content_sha256"] = "a"*64
        with self.assertRaises(ValueError):
            self.project()
        self.assertEqual(self.project(retrieved=[canonical_sha256(self.row["sources"][0])])
                         ["counts"]["source_reported"], 1)

    def test_corroborated_requires_review_of_exact_claim(self):
        self.row["level"] = "corroborated"
        self.row["sources"][0]["content_sha256"] = "a"*64
        self.row["sources"].append(dict(url="https://example.org/evidence",
                                        retrieved_at=12, content_sha256="b"*64))
        receipts = [canonical_sha256(s) for s in self.row["sources"]]
        review = canonical_sha256(self.row)
        with self.assertRaises(ValueError):
            self.project(retrieved=receipts)
        self.assertEqual(self.project(retrieved=receipts, reviewed=[review])
                         ["counts"]["corroborated"], 1)
        self.row["claim"] = "Changed claim"
        with self.assertRaises(ValueError):
            self.project(retrieved=receipts, reviewed=[review])

    def test_duplicate_future_and_invalid_url_rejected(self):
        with self.assertRaises(ValueError):
            self.project(rows=[self.row, deepcopy(self.row)])
        for change in (dict(retrieved_at=21), dict(url="file:///etc/passwd"),
                       dict(url="https://user:pass@example.com/")):
            row = deepcopy(self.row)
            row["sources"][0].update(change)
            with self.assertRaises(ValueError):
                self.project(rows=[row])

    def test_empty_slice_is_explicitly_empty(self):
        self.assertEqual(sum(self.project(rows=[])["counts"].values()), 0)
