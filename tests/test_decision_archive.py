"""Actual private persistence plus synthetic reconciled receipts."""
from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from penny.qc.common import canonical_bytes
from penny.runtime.decision_archive import persist_decision, load_decision, decision_context
import test_decision_learning as fixtures


class DecisionArchiveTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.root.chmod(0o700)
        fixture = fixtures.DecisionLearningTests()
        fixture.setUp()
        self.message, self.detail = fixture.message, fixture.detail
        self.receipt = fixture.receipt(self.message)

    def persist(self, receipt=None):
        return persist_decision(self.root, self.message, self.detail,
                                self.receipt if receipt is None else receipt, now=101)

    def context(self, role="research", topics=None, receipts=None):
        return decision_context(self.root, [self.receipt] if receipts is None else receipts,
            authenticated_role=role, allowed_topics={"coloring"} if topics is None else topics,
            now=101, max_records=4, limit=2)

    def test_persist_and_reload_without_duplicate(self):
        key = self.persist()
        self.assertEqual(self.persist(), key)
        self.assertEqual(len(list(self.root.glob("*.json"))), 1)
        self.assertEqual(load_decision(self.root, self.receipt, now=101)["actor"], "penny")
        lessons = self.context()
        self.assertEqual(len(lessons), 1)
        self.assertIn("Demand evidence insufficient", lessons[0].lesson)

    def test_qc_cannot_read_decisions_even_when_given_receipt(self):
        self.persist()
        with patch("penny.runtime.decision_archive.load_decision") as load:
            self.assertEqual(self.context(role="qc"), ())
            load.assert_not_called()
        self.assertEqual(self.context(topics={"unrelated"}), ())

    def test_conflicting_receipt_and_missing_archive_fail(self):
        with self.assertRaises(FileNotFoundError):
            self.context()
        self.persist()
        changed = replace(self.receipt, applied_at=99)
        with self.assertRaisesRegex(ValueError, "Conflicting"):
            self.persist(changed)
        with self.assertRaisesRegex(ValueError, "differs"):
            load_decision(self.root, changed, now=101)

    def test_tampered_lesson_refused(self):
        key = self.persist()
        path = self.root / (key + ".json")
        row = json.loads(path.read_bytes())
        row["lesson"]["lesson"] = "Fake lesson"
        path.write_bytes(canonical_bytes(row))
        with self.assertRaisesRegex(ValueError, "differs"):
            self.context()

    def test_duplicate_receipts_fail_closed(self):
        self.persist()
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            self.context(receipts=[self.receipt, self.receipt])

    def test_wrong_role_and_unreconciled_receipt_refused(self):
        self.persist()
        with self.assertRaisesRegex(ValueError, "role"):
            self.context(role="other")
        with self.assertRaisesRegex(ValueError, "reconciled"):
            self.context(receipts=[None])
