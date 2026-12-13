"""Regression coverage for owner canary checks; never uses real credentials."""
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import unittest
from contextlib import ExitStack
from unittest.mock import Mock
from types import SimpleNamespace

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from verify_p01_native_boundary import canary, shell, protected_roots


class NativeBoundaryTests(unittest.TestCase):
    def test_denial_requires_kernel_reason(self):
        env=Mock()
        for result in ({"returncode":0,"output":"Permission denied"},
                       {"returncode":1,"output":"unrelated error"},
                       {"returncode":None,"output":"Operation not permitted"}):
            env.execute.return_value=result
            with self.assertRaises(RuntimeError):
                shell(env,"fixture",allowed=False)
        env.execute.return_value={"returncode":1,"output":"Operation not permitted"}
        shell(env,"fixture",allowed=False)
        with self.assertRaises(RuntimeError):
            shell(env,"fixture",allowed=True)

    def test_canary_preserves_existing_files_and_cleans_up(self):
        with TemporaryDirectory() as folder:
            root=Path(folder).resolve()
            existing=root/"existing.txt"
            existing.write_text("keep")
            with ExitStack() as stack:
                path=canary(stack,root,"test")
                self.assertEqual(path.read_text(),"test")
                self.assertNotEqual(path,existing)
            self.assertFalse(path.exists())
            self.assertEqual(existing.read_text(),"keep")

    def test_local_route_preserves_retired_reviewer_root(self):
        home=Path("/fixture")
        policy=SimpleNamespace(remote=None,db=str(home/"board/kanban.db"),
            submission=SimpleNamespace(archive_root=str(home/"archive")),
            log_root=str(home/"logs"),receipt_root=str(home/"receipts"),good_root=str(home/"Good"))
        roots=protected_roots(home,policy)
        self.assertEqual(len(roots),8)
        self.assertIn(home/".penny-reviewer",roots)
        policy.remote=SimpleNamespace(root=home/".penny-reviewer")
        self.assertEqual(protected_roots(home,policy),roots)
        policy.remote.root=home/"unexpected"
        with self.assertRaises(ValueError):
            protected_roots(home,policy)
