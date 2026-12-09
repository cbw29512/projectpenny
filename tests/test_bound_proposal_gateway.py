"""Synthetic gateway admission regressions; no actual network, model or scheduler."""
from contextlib import contextmanager
from hashlib import sha256
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from penny.runtime import bound_proposal_gateway as gateway
from penny.runtime.proposal_source_review import parse_source_review


class ProposalGatewayAdmissionTests(unittest.TestCase):
    def setUp(self):
        self.agent = Mock()
        self.context = {"task_id": "synthetic", "profile": "penny-research",
                        "context": "Synthetic context"}
        self.policy = SimpleNamespace(source_review=None, capture_plan=None,
            lane=SimpleNamespace(db="/synthetic", qc_profile="qc"))
        self.connect = Mock(side_effect=self.connection)
        module = ModuleType("hermes_cli.kanban_db_connect")
        module.connect_closing = self.connect
        parent = ModuleType("hermes_cli")
        parent.__path__ = []
        patcher = patch.dict(sys.modules, {"hermes_cli": parent,
                            "hermes_cli.kanban_db_connect": module})
        patcher.start()
        self.addCleanup(patcher.stop)
        for name in ("load_proposal_policy", "resolve_capture", "prepare_turn",
                     "run_proposal_review"):
            p = patch.object(gateway, name)
            setattr(self, name, p.start())
            self.addCleanup(p.stop)
        self.load_proposal_policy.return_value = self.policy
        self.resolve_capture.return_value = self.policy
        p = patch.object(gateway, "time", return_value=1000)
        p.start()
        self.addCleanup(p.stop)

    @contextmanager
    def connection(self, path):
        yield object()

    def invoke(self):
        return gateway.run_proposal_turn(self.agent, {"text": "Synthetic"},
                     [], self.context, turn_author="fixture")

    def source(self, captured_at):
        content = "Synthetic quote"
        return parse_source_review({"sources": [{"source_id": "s",
            "url": "https://example.org/", "captured_at": captured_at,
            "sha256": sha256(content.encode()).hexdigest(), "content": content}],
            "max_source_age": 100, "max_receipt_age": 60, "key_hex": "ab"*32})

    def test_legacy_policy_stops_before_inference_or_capture(self):
        with self.assertRaisesRegex(ValueError, "review route required"):
            self.invoke()
        self.connect.assert_not_called()
        self.resolve_capture.assert_not_called()
        self.agent.run_conversation.assert_not_called()

    def test_stale_or_future_sources_stop_all_roles_before_execution(self):
        for stamp in (899, 1001):
            for role in ("penny-research", "qc", "penny"):
                with self.subTest(stamp=stamp, role=role):
                    self.policy.source_review = self.source(stamp)
                    self.context["profile"] = role
                    with self.assertRaisesRegex(RuntimeError, "stale or future"):
                        self.invoke()
        self.prepare_turn.assert_not_called()
        self.run_proposal_review.assert_not_called()
        self.agent.run_conversation.assert_not_called()

    def test_fresh_source_preserves_existing_independent_qc_route(self):
        self.policy.source_review = self.source(900)
        self.context["profile"] = "qc"
        self.run_proposal_review.return_value = {"state": "decision"}
        self.assertTrue(self.invoke()["completed"])
        self.run_proposal_review.assert_called_once_with(self.context, self.policy)
        self.agent.run_conversation.assert_not_called()

    def test_product_policy_preserves_existing_fallback(self):
        self.load_proposal_policy.return_value = None
        self.assertIsNone(self.invoke())
        self.connect.assert_not_called()
        self.agent.run_conversation.assert_not_called()
