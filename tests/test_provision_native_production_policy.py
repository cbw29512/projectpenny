"""Offline checks for the owner policy provisioner's preflight helpers."""
from hashlib import sha256
import importlib.util
from pathlib import Path
import sqlite3
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/provision_native_production_policy.py"
SPEC = importlib.util.spec_from_file_location("provision_native_policy", SCRIPT)
provision = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(provision)


class ProvisionPolicyTests(unittest.TestCase):
    def test_approved_bytes_requires_exact_digest(self):
        raw = b'{"test":true}'
        def reader(root, key, *, max_bytes):
            self.assertEqual(max_bytes, 8 * 1024 * 1024)
            return raw
        self.assertEqual(provision.approved_bytes(
            Path("/private"), "key", sha256(raw).hexdigest(), read_record=reader), raw)
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            provision.approved_bytes(Path("/private"), "key", "0" * 64,
                                     read_record=reader)

    def test_disjoint_candidate_storage(self):
        root = Path("/private/policies")
        workspace = Path("/work/product")
        provision.check_disjoint(Path("/private/staging"), root, workspace)
        for stage in (root, root / "staging", workspace / "staging", Path("/work")):
            with self.subTest(stage=stage):
                with self.assertRaisesRegex(ValueError, "overlaps"):
                    provision.check_disjoint(stage, root, workspace)

    def test_task_must_exist_and_be_blocked(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            db = root / "kanban.db"
            workspace = root / "workspace"
            workspace.mkdir()
            conn = sqlite3.connect(db)
            try:
                conn.execute("CREATE TABLE tasks (id TEXT PRIMARY KEY, status TEXT, workspace_path TEXT, assignee TEXT, workspace_kind TEXT)")
                conn.executemany("INSERT INTO tasks VALUES (?,?,?,?,?)", [
                    ("held", "blocked", str(workspace), "penny", "dir"),
                    ("running", "running", str(workspace), "penny", "dir"),
                    ("wrong", "blocked", str(root), "penny", "dir"),
                    ("wrong-owner", "blocked", str(workspace), "qc", "dir"),
                    ("missing-workspace", "blocked", None, "penny", "dir"),
                    ("wrong-kind", "blocked", str(workspace), "penny", "none"),
                ])
                conn.commit()
            finally:
                conn.close()
            before = db.read_bytes()
            provision.check_task(db, "held", str(workspace))
            for task in ("running", "missing", "wrong", "wrong-owner", "missing-workspace", "wrong-kind"):
                with self.subTest(task=task):
                    with self.assertRaises(ValueError):
                        provision.check_task(db, task, str(workspace))
            self.assertEqual(db.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
