"""Protected route tests use disposable files and no physical network."""
from dataclasses import asdict, replace
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from penny.qc.adapter_config import AdapterConfig
from penny.qc.common import canonical_bytes
from penny.qc.private_record import persist_private_record
from penny.runtime.bound_proposal_worker import ProposalTurn
from penny.runtime.research_route import parse_reference, execute_turn, route_key, SCHEMA
from penny.runtime.research_inference import ResearchResult


class ResearchRouteTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.policy_root = self.root/".penny-native"
        self.route_root = self.root/".penny-research-link"
        self.work = self.root/"work"
        self.archive = self.root/"archive"
        for path in (self.policy_root, self.route_root, self.work, self.archive):
            path.mkdir(mode=0o700)
        self.config = AdapterConfig("fixture", "a"*64, 65536, None,
                                    20000, 4096, 2097152, 300)
        self.key = self.route_root/"identity"
        self.known = self.route_root/"known"
        for path in (self.key, self.known):
            path.write_text("synthetic")
            path.chmod(0o600)
        self.row = {"schema": SCHEMA, "task_id": "fixture", "model": asdict(self.config),
                    "link": {"host":"192.0.2.1", "identity":str(self.key),
                             "known_hosts":str(self.known)}}
        self.context = {"task_id":"fixture", "profile":"penny-research"}
        self.turn = ProposalTurn("research", None, "Prepared prompt")
        self.policy = SimpleNamespace(lane=SimpleNamespace(task_id="fixture",
            research_profile="penny-research", workspace=str(self.work)),
            archive_root=str(self.archive), max_result_bytes=1000, source_review=object())
        self.install()

    def install(self):
        raw = canonical_bytes(self.row)
        path = self.route_root/(route_key("fixture")+".json")
        if path.exists():
            path.unlink()
        persist_private_record(self.route_root, route_key("fixture"), raw)
        self.policy.research_route = parse_reference(
            {"credential_sha256":sha256(raw).hexdigest()}, task_id="fixture",
            policy_root=self.policy_root, workspace=self.work, archive_root=self.archive)

    def execute(self):
        return execute_turn(self.context, self.policy, self.turn, "Prepared prompt")

    def test_bound_record_dispatches_exact_config_and_only_prompt(self):
        with patch("penny.runtime.research_route.exchange",
                   return_value=ResearchResult("Untrusted result", 10, 5)) as exchange:
            self.assertEqual(self.execute(), "Untrusted result")
            self.assertEqual(exchange.call_args.args, (self.config, "Prepared prompt"))
            self.assertEqual(exchange.call_args.kwargs["max_result_bytes"], 1000)
            self.assertNotIn("context", exchange.call_args.kwargs)

    def test_wrong_role_and_task_refused_before_read(self):
        with patch("penny.runtime.research_route.read_private_record") as read:
            for context in ({"task_id":"foreign","profile":"penny-research"},
                            {"task_id":"fixture","profile":"qc"}):
                self.context = context
                with self.assertRaises(ValueError):
                    self.execute()
            read.assert_not_called()

    def test_changed_record_refused(self):
        self.policy.research_route = replace(self.policy.research_route,
                                             credential_sha256="b"*64)
        with patch("penny.runtime.research_route.exchange") as exchange:
            with self.assertRaisesRegex(ValueError, "route changed"):
                self.execute()
            exchange.assert_not_called()

    def test_foreign_identity_path_cannot_be_reused(self):
        outside = self.root/"operator-key"
        outside.write_text("synthetic")
        outside.chmod(0o600)
        self.row["link"]["identity"] = str(outside)
        self.install()
        with patch("penny.runtime.research_route.exchange") as exchange:
            with self.assertRaisesRegex(ValueError, "dedicated root"):
                self.execute()
            exchange.assert_not_called()

    def test_missing_sources_never_reads_route(self):
        self.policy.source_review = None
        with patch("penny.runtime.research_route.read_private_record") as read:
            with self.assertRaises(ValueError):
                self.execute()
            read.assert_not_called()

    def test_transport_failure_propagates(self):
        with patch("penny.runtime.research_route.exchange", side_effect=TimeoutError):
            with self.assertRaises(TimeoutError):
                self.execute()
