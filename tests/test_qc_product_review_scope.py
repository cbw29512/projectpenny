"""Read-only product scope discovery with real protected record storage."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from read_product_review_metrics import discover_approved, PROPOSAL_SCHEMAS
from penny.qc.common import canonical_bytes, canonical_sha256
from penny.qc.private_record import persist_private_record


class ProductReviewScopeTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()

    def record(self, task_id, row, *, board="penny-business"):
        key = canonical_sha256({"board": board, "task_id": task_id})
        persist_private_record(self.root, key, canonical_bytes(row))

    def test_mixed_company_policies_preserve_product_scope(self):
        self.record("product", {"schema": "penny.native-policy/v1",
                                "board": "penny-business", "task_id": "product"})
        for index, schema in enumerate(sorted(PROPOSAL_SCHEMAS)):
            task = f"research-{index}"
            self.record(task, {"schema": schema, "lane": {
                "board": "penny-business", "task_id": task}})
        self.assertEqual(discover_approved(self.root), ["product"])

    def test_proposal_identity_mismatch_is_not_silently_skipped(self):
        self.record("expected", {"schema": sorted(PROPOSAL_SCHEMAS)[0],
            "lane": {"board": "penny-business", "task_id": "different"}})
        with self.assertRaises(ValueError):
            discover_approved(self.root)

    def test_proposal_only_is_not_zero_product_reviews(self):
        self.record("research", {"schema": sorted(PROPOSAL_SCHEMAS)[0],
            "lane": {"board": "penny-business", "task_id": "research"}})
        with self.assertRaises(ValueError):
            discover_approved(self.root)

    def test_unknown_nested_schema_is_not_excluded(self):
        self.record("foreign", {"schema": "foreign", "lane": {
            "board": "penny-business", "task_id": "foreign"}})
        with self.assertRaises((KeyError, ValueError)):
            discover_approved(self.root)
