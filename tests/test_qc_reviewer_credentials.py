"""Shared native policy must not read or carry reviewer secrets."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from penny.qc.common import canonical_bytes, canonical_sha256
from penny.qc.private_record import persist_private_record
from penny.qc.reviewer_credentials import parse_reference, read_reviewer


class ReviewerCredentialTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.policy = self.root / ".penny-native"
        self.workspace = self.root / "workspace"
        self.review = self.root / ".penny-reviewer"
        for path in (self.policy, self.workspace, self.review):
            path.mkdir(mode=0o700)
        self.row = {"schema": "penny.remote-reviewer/v1", "task_id": "task-1",
                    "remote": {"token": "synthetic-only"}}
        self.raw = canonical_bytes(self.row)
        self.digest = sha256(self.raw).hexdigest()
        self.key = canonical_sha256({"board": "penny-business", "task_id": "task-1",
                                     "purpose": "remote-reviewer"})

    def reference(self, row=None, task="task-1", workspace=None):
        return parse_reference(row or {"credential_sha256": self.digest},
            task_id=task, policy_root=self.policy,
            workspace=workspace or self.workspace, protected_paths=[])

    def test_preflight_never_opens_secret(self):
        with patch("penny.qc.reviewer_credentials.read_private_record",
                   side_effect=AssertionError("credential access")):
            ref = self.reference()
        self.assertNotIn("synthetic-only", repr(ref))

    def test_inline_credential_refused(self):
        with self.assertRaises(ValueError):
            self.reference({"credential_sha256": self.digest, "token": "synthetic"})

    def test_exact_private_record(self):
        persist_private_record(self.review, self.key, self.raw)
        self.assertEqual(read_reviewer(self.reference()), self.row["remote"])

    def test_missing_record(self):
        with self.assertRaises(FileNotFoundError):
            read_reviewer(self.reference())

    def test_tampered_record(self):
        persist_private_record(self.review, self.key, b"{}")
        with self.assertRaises(ValueError):
            read_reviewer(self.reference())

    def test_foreign_record(self):
        self.row["task_id"] = "other"
        raw = canonical_bytes(self.row)
        persist_private_record(self.review, self.key, raw)
        with self.assertRaises(ValueError):
            read_reviewer(self.reference({"credential_sha256": sha256(raw).hexdigest()}))

    def test_workspace_overlap_refused(self):
        with self.assertRaises(ValueError):
            self.reference(workspace=self.root)
