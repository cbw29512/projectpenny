"""Exercise actual held-board staging without live Hermes or host credentials."""
from dataclasses import asdict, replace
from hashlib import sha256
from pathlib import Path
import sqlite3
import unittest

from scripts.stage_calculator_policy import stage_candidate
from scripts.restage_calculator_activation import calculator_limits
from penny.qc.calculator_policy_candidate import TASK
from penny.qc.browser_credentials import browser_key
from penny.qc.common import canonical_sha256
from penny.qc.private_record import read_private_record
from test_qc_calculator_policy_candidate import CalculatorPolicyCandidateTests


class CalculatorStagingTests(unittest.TestCase):
    def setUp(self):
        case = CalculatorPolicyCandidateTests()
        case.setUp()
        self.addCleanup(case.doCleanups)
        self.home = case.root.parent
        self.root = case.root
        self.stage = self.home / "stage"
        self.stage.mkdir(mode=0o700)
        (self.home / ".penny-browser-reviewer").mkdir(mode=0o700)
        self.db = self.home / ".hermes/kanban/boards/penny-business/kanban.db"
        self.db.parent.mkdir(parents=True)
        self.deployment = {**case.deployment, "db": str(self.db)}
        self.workspace = self.home / "Penny/products/profit-calculator"
        self.workspace.mkdir(parents=True, mode=0o700)
        self.deployment["workspace"] = str(self.workspace)
        self.artifact = self.workspace / "index.html"
        for name,raw in case.artifacts.items():
            (self.workspace/name).write_bytes(raw)
        with sqlite3.connect(self.db) as conn:
            conn.execute("CREATE TABLE tasks (id TEXT, status TEXT, workspace_path TEXT, assignee TEXT, workspace_kind TEXT)")
            conn.execute("INSERT INTO tasks VALUES (?,?,?,?,?)",
                (TASK, "blocked", str(self.workspace), "penny", "dir"))
        self.contract = case.contract
        self.credential = case.credential
        for key in ("identity", "known_hosts"):
            Path(self.credential["link"][key]).chmod(0o600)
        self.proofs = {"diagnostic": b"synthetic diagnostic",
                       "host_isolation": b"synthetic host",
                       "reviewer_isolation": b"synthetic reviewer"}
        self.commissioning = {**case.commissioning, **{
            key+"_sha256": sha256(raw).hexdigest() for key, raw in self.proofs.items()}}

    def stage_policy(self, **overrides):
        args = dict(stage=self.stage, root=self.root, home=self.home,
                    deployment=self.deployment, contract=self.contract,
                    credential=self.credential, commissioning=self.commissioning,
                    **self.proofs)
        return stage_candidate(**{**args, **overrides})

    def test_publish_only_to_staging_and_preserve_board_and_product(self):
        original = self.db.read_bytes()
        before = self.artifact.read_bytes()
        report = self.stage_policy()
        key = canonical_sha256({"board":"penny-business","task_id":TASK})
        self.assertEqual(sha256(read_private_record(self.stage,key,max_bytes=65536)).hexdigest(),
                         report["policy_sha256"])
        self.assertEqual(sha256(read_private_record(self.stage,browser_key(TASK),max_bytes=16384)).hexdigest(),
                         report["credential_sha256"])
        self.assertEqual(self.db.read_bytes(), original)
        self.assertEqual(self.artifact.read_bytes(), before)
        self.assertEqual(list(self.root.iterdir()), [])
        self.assertEqual(self.stage_policy(), report)

    def test_p01_criterion_budget_refuses_and_calculator_budget_stages(self):
        limits=calculator_limits()
        original=self.db.read_bytes()
        with self.assertRaisesRegex(ValueError,"exact disjoint partition"):
            self.stage_policy(deployment={**self.deployment,"limits":asdict(replace(limits,max_criteria=3))})
        self.assertEqual(list(self.stage.iterdir()),[])
        result=self.stage_policy(deployment={**self.deployment,"limits":asdict(limits)})
        self.assertFalse(result["production_authorized"])
        self.assertEqual(self.db.read_bytes(),original)

    def test_broad_legacy_workspace_cannot_be_provisioned(self):
        broad = self.home / "Penny"
        (broad / "index.html").write_bytes(b"wrong artifact")
        with sqlite3.connect(self.db) as conn:
            conn.execute("UPDATE tasks SET workspace_path=?", (str(broad),))
        with self.assertRaisesRegex(ValueError, "Narrow the held calculator workspace"):
            self.stage_policy(deployment={**self.deployment,"workspace":str(broad)})
        self.assertEqual(list(self.stage.iterdir()), [])

    def test_tampered_proof_or_active_task_stops_before_staging(self):
        with self.assertRaises(ValueError):
            self.stage_policy(reviewer_isolation=b"changed")
        self.assertEqual(list(self.stage.iterdir()), [])
        with sqlite3.connect(self.db) as conn:
            conn.execute("UPDATE tasks SET status='running'")
        with self.assertRaises(ValueError):
            self.stage_policy()
        self.assertEqual(list(self.stage.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
