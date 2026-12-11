"""Every admitted producer receives its actual owner-approved acceptance scope."""
from types import SimpleNamespace as Row
from unittest.mock import MagicMock, patch
import unittest

from penny.qc.producer_contract_context import render_producer_contract
from penny.qc.production_learning import bound_production_context
from penny.qc.p01_web_contract import CONTRACT_ID, CONTRACT_VERSION, CRITERIA, PATHS
from test_qc_request import LIMITS


class ProducerContractTests(unittest.TestCase):
    def setUp(self):
        self.policy = Row(db="/private/db",limits=LIMITS,
            submission=Row(producer_profile="penny",contract_id=CONTRACT_ID,
                contract_version=CONTRACT_VERSION,criteria=CRITERIA,approved_paths=PATHS,
                archive_root="/secret/archive"),
            production_learning_scope=None,production_reference_context=None,
            reference="private-answer-key",remote="private-token",receipt_root="/private/receipts")

    def test_prospective_scope_has_all_paths_and_no_private_fields(self):
        prompt = render_producer_contract(self.policy)
        for path in PATHS:
            self.assertIn(path,prompt)
        for _, criterion in CRITERIA:
            self.assertIn(criterion,prompt)
        for private in ("private-answer-key","private-token","/private/db",
                        "/secret/archive","/private/receipts"):
            self.assertNotIn(private,prompt)
        self.assertIn("older card instructions differ",prompt)

    def test_producer_handoff_uses_policy_selected_native_tool(self):
        prompt = render_producer_contract(self.policy)
        for instruction in (
            "Check existing deliverables and required producer tests once",
            "immediately call the native kanban_request_review",
            "tool with a concise summary",
            "trusted handler selects the reviewer",
            "Do not discover reviewer profiles",
            "invoke the Hermes CLI",
            "Do not add redundant report updates or Git commits",
            "preserve the artifacts and report the exact error",
            "do not attempt alternative shell or direct database transitions",
        ):
            self.assertIn(instruction, prompt)
        self.assertNotIn(self.policy.reference, prompt)
        self.assertNotIn(self.policy.remote, prompt)

    def test_general_learning_is_part_of_every_producer_contract(self):
        prompt = render_producer_contract(self.policy)
        for instruction in (
            "practical experience, not fixed recipes",
            "approved reference excerpts and verified prior outcomes",
            "permitted research and tool discovery",
            "small reversible example before scaling",
            "never assume that an old pass certifies a new artifact",
            "existing task checkpoint or required verification report",
            "routine repair and retesting within existing authority",
            "missing capability or permission only when it prevents progress",
        ):
            self.assertIn(instruction, prompt)
        self.assertNotIn(self.policy.reference, prompt)
        self.assertNotIn(self.policy.remote, prompt)

    def test_native_producer_without_optional_learning_still_gets_contract(self):
        context = {"task_id":"t_15b3dc44","run_id":4,"profile":"penny"}
        with patch("penny.qc.production_learning.load_policy",return_value=self.policy), \
             patch("penny.qc.bound_runtime._claim") as claim, \
             patch("penny.qc.production_learning.hermes_review._kernel") as kernel:
            kernel.return_value.list_runs.return_value = [Row(id=4,started_at=100)]
            prompt = bound_production_context(context,connect=MagicMock(),clock=lambda:101)
            self.assertIn(CONTRACT_ID,prompt)
            self.assertEqual(claim.call_count,2)
            claim.side_effect = ValueError("stale producer")
            with self.assertRaises(ValueError):
                bound_production_context(context,connect=MagicMock(),clock=lambda:101)

    def test_commissioned_browser_role_supersedes_stale_local_instructions(self):
        baseline = render_producer_contract(self.policy)
        self.assertNotIn("independent QC owns browser execution", baseline)
        self.policy.browser_commissioning = Row(credential_sha256="private-browser-pin")
        prompt = render_producer_contract(self.policy)
        for expected in (
            "independent QC owns browser execution",
            "A local producer browser is not required for handoff",
            "supersedes older card and workspace instructions",
            "do not claim a browser pass",
            "mandatory for QC",
            "native board transition",
        ):
            self.assertIn(expected, prompt)
        self.assertNotIn("private-browser-pin", prompt)
        self.assertTrue(prompt.startswith(baseline))
        self.policy.browser_commissioning = None
        self.assertEqual(render_producer_contract(self.policy), baseline)

    def test_invalid_contract_fails_closed(self):
        for criteria, paths in ((CRITERIA,frozenset({"../outside"})),
                                ((("duplicate","One"),("duplicate","Two")),PATHS),
                                ((("bad","x"*1001),),PATHS)):
            self.policy.submission.criteria = criteria
            self.policy.submission.approved_paths = paths
            with self.assertRaises(ValueError):
                render_producer_contract(self.policy)


if __name__ == "__main__":
    unittest.main()
