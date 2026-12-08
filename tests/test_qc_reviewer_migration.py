"""Migration preserves other policy fields and safely retries interrupted writes."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from penny.qc.common import canonical_bytes, canonical_sha256
from penny.qc.ollama_transport import strict_json
from penny.qc.private_record import persist_private_record, read_private_record
from penny.qc.reviewer_credentials import parse_reference, reviewer_key
from penny.qc.reviewer_migration import migrate, prepare


class MigrationTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        home = Path(temp.name).resolve()
        self.root = home / ".penny-native"
        self.review = home / ".penny-reviewer"
        self.workspace = home / "work"
        for path in (self.root, self.review, self.workspace):
            path.mkdir(mode=0o700)
        self.row = {"schema": "penny.native-remote-text-policy/v1",
                    "board": "penny-business", "task_id": "task-1",
                    "submission": {"workspace": str(self.workspace)},
                    "remote": {"token": "synthetic-secret"}, "other": [1, 2]}
        self.raw = canonical_bytes(self.row)
        self.key = canonical_sha256({"board": "penny-business", "task_id": "task-1"})
        persist_private_record(self.root, self.key, self.raw)
        def validate(row, task_id, *, root):
            ref = parse_reference(row["remote"], task_id=task_id, policy_root=root,
                                  workspace=self.workspace, protected_paths=[])
            return SimpleNamespace(remote=ref, submission=SimpleNamespace(
                                   workspace=str(self.workspace)))
        p = patch("penny.qc.reviewer_migration.validate_policy", side_effect=validate)
        p.start()
        self.addCleanup(p.stop)
        p = patch("penny.qc.reviewer_migration.parse_remote")
        p.start()
        self.addCleanup(p.stop)

    def replace(self, path, raw, mode):
        self.assertEqual(mode, 0o600)
        path.write_bytes(raw)

    def test_prepare_does_not_mutate_and_keeps_noncredential_fields(self):
        desired, record, _ = prepare("task-1", self.raw, root=self.root)
        self.assertNotIn(b"synthetic-secret", desired)
        self.assertEqual(strict_json(desired)["other"], self.row["other"])
        self.assertEqual(strict_json(desired)["remote"]["credential_sha256"],
                         sha256(record).hexdigest())
        self.assertEqual(read_private_record(self.root, self.key, max_bytes=10000), self.raw)

    def test_interrupted_write_is_retryable(self):
        def fail(*args):
            raise OSError("synthetic failure")
        with self.assertRaises(OSError):
            migrate("task-1", root=self.root, replace=fail)
        self.assertEqual(read_private_record(self.root, self.key, max_bytes=10000), self.raw)
        self.assertEqual(migrate("task-1", root=self.root, replace=self.replace), "migrated")
        self.assertEqual(migrate("task-1", root=self.root, replace=fail), "already-migrated")

    def test_conflicting_private_record_prevents_replacement(self):
        persist_private_record(self.review, reviewer_key("task-1"), b"{}")
        with self.assertRaises(ValueError):
            migrate("task-1", root=self.root, replace=self.replace)
        self.assertEqual(read_private_record(self.root, self.key, max_bytes=10000), self.raw)

    def test_foreign_policy_refused(self):
        with self.assertRaises(ValueError):
            prepare("other", self.raw, root=self.root)
