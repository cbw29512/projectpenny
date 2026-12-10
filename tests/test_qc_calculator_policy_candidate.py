"""Calculator policy builder uses approved inputs; never publishes a live policy."""
from copy import deepcopy
from hashlib import sha256
import unittest

from penny.qc.calculator_policy_candidate import prepare_candidate, TASK
from penny.qc.common import canonical_bytes
from penny.qc.ollama_transport import strict_json
from test_qc_commissioned_web_policy import CommissionedWebPolicyTests


class CalculatorPolicyCandidateTests(unittest.TestCase):
    def setUp(self):
        case = CommissionedWebPolicyTests()
        case.setUp()
        self.addCleanup(case.doCleanups)
        row = case.row
        self.root = case.root
        self.deployment = {key: row[key] for key in (
            "db", "log_root", "receipt_root", "good_root", "limits")}
        for key in ("workspace", "archive_root"):
            self.deployment[key] = row["submission"][key]
        for key in ("model", "principal"):
            self.deployment[key] = row["review_policy"][key]
        self.contract = {key: row["submission"][key] for key in (
            "contract_id", "contract_version", "criteria")}
        for key in ("semantic_map", "execution_map"):
            self.contract[key] = row["review_policy"][key]
        self.credential = {"schema": "penny.browser-reviewer/v1", "task_id": TASK,
            "link": {"host": case.cfg.host, "identity": case.cfg.identity,
                     "known_hosts": case.cfg.known_hosts}}
        self.commissioning = {**row["commissioning"], "task_id": TASK,
            "credential_sha256": sha256(canonical_bytes(self.credential)).hexdigest()}
        self.raw = b"<html>Existing calculator</html>"

    def prepare(self, **overrides):
        inputs = dict(deployment=self.deployment, contract=self.contract,
                      raw_html=self.raw, credential=self.credential,
                      commissioning=self.commissioning, policy_root=self.root)
        return prepare_candidate(**{**inputs, **overrides})

    def test_exact_candidate_is_held_and_preserves_contract(self):
        raw, credential, report = self.prepare()
        row = strict_json(raw)
        self.assertEqual(row["task_id"], TASK)
        self.assertEqual(row["submission"]["criteria"], self.contract["criteria"])
        self.assertEqual(row["review"]["correction_limit"], 1)
        self.assertEqual(report["policy_sha256"], sha256(raw).hexdigest())
        self.assertEqual(row["browser"]["credential_sha256"], sha256(credential).hexdigest())
        self.assertEqual(report["artifact_sha256"], sha256(self.raw).hexdigest())
        self.assertFalse(report["production_authorized"])
        self.assertEqual(list(self.root.iterdir()), [])

    def test_missing_contract_coverage_or_commissioning_refused(self):
        bad = deepcopy(self.contract)
        bad["execution_map"].pop("layout")
        with self.assertRaises(ValueError):
            self.prepare(contract=bad)
        with self.assertRaises(ValueError):
            self.prepare(commissioning={})
        with self.assertRaises(ValueError):
            self.prepare(credential={**self.credential, "task_id": "other"})
        with self.assertRaises(ValueError):
            self.prepare(raw_html=b"")


if __name__ == "__main__":
    unittest.main()
