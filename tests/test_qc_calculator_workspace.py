"""Regression for the actual legacy broad calculator workspace."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock
import unittest

from scripts.reconcile_calculator_workspace import reconcile, TASK, RELATIVE


class CalculatorWorkspaceTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.broad = self.home / "Penny"
        self.target = self.broad / RELATIVE
        self.target.mkdir(parents=True)
        self.raw = b"existing calculator"
        (self.target / "index.html").write_bytes(self.raw)
        self.task = SimpleNamespace(status="blocked", assignee="penny",
            workspace_kind="dir", current_run_id=None, claim_lock=None,
            workspace_path=str(self.broad))
        self.kb = Mock()
        self.kb.get_task.return_value = self.task
        def narrow(conn, task, path):
            self.task.workspace_path = str(path)
        self.setter = Mock(side_effect=narrow)

    def run_repair(self, **overrides):
        args = dict(kb=self.kb,setter=self.setter,
            capture=lambda path:(path/"index.html").read_bytes(),
            expected_digest=sha256(self.raw).hexdigest())
        return reconcile(None,self.home,**{**args,**overrides})

    def test_legacy_path_narrowed_without_moving_artifact(self):
        self.assertFalse(self.run_repair()["applied"])
        self.setter.assert_not_called()
        report = self.run_repair(apply=True)
        self.setter.assert_called_once_with(None,TASK,self.target)
        self.assertEqual(report["previous_workspace"],str(self.broad))
        self.assertEqual(self.task.workspace_path,str(self.target))
        self.assertEqual((self.target/"index.html").read_bytes(),self.raw)
        self.assertFalse(report["task_released"])
        self.run_repair(apply=True)
        self.setter.assert_called_once()

    def test_foreign_active_or_changed_artifact_refused(self):
        for key,value in (("status","running"),("claim_lock","live"),
                          ("workspace_path",str(self.home))):
            before=getattr(self.task,key)
            setattr(self.task,key,value)
            with self.assertRaises(ValueError):
                self.run_repair(apply=True)
            setattr(self.task,key,before)
        with self.assertRaises(ValueError):
            self.run_repair(apply=True,expected_digest="0"*64)
        self.setter.assert_not_called()


if __name__ == "__main__":
    unittest.main()
