"""Exercise the reviewer-to-proxy path over real loopback HTTP."""
from dataclasses import replace
from hashlib import sha256
import json
from threading import Thread
from unittest import TestCase
from unittest.mock import patch

from penny.qc.adapter_config import AdapterConfig
from penny.qc.inspection import inspect_submission
from penny.qc.proxy_http import ProxyServer
from penny.qc.proxy_protocol import ProxyProtocol
from penny.qc.proxy_state import ProxyState
from penny.qc.remote_client import RemoteClient
from penny.qc.remote_transport import ProxyTransport
from penny.qc.request import manifest_sha256
from penny.qc.semantic_adapter import SemanticAdapter
from test_qc_result import LIMITS, request

TOKEN = "fixture-only-" + "x" * 32
MODEL = "qwen3:14b"
DIGEST = "a" * 64


class RemoteTests(TestCase):
    def setUp(self):
        self.cfg = AdapterConfig(MODEL, DIGEST, 8192, True, 4000, 2048, 65536, 30)
        self.calls = []
        self.state = ProxyState(SemanticAdapter(self.cfg, self.fake_ollama),
            max_idle_age=30, max_operation_age=60, clock=lambda: 1000)
        self.assertTrue(self.state.probe())
        protocol = ProxyProtocol(self.state, token=TOKEN, max_body_bytes=65536)
        self.server = ProxyServer(0, protocol)
        self.thread = Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05})
        self.thread.start()
        self.addCleanup(self.close_server)
        self.transport = ProxyTransport(port=self.server.server_address[1], token=TOKEN,
            timeout=3, max_request_bytes=65536, max_response_bytes=65536)
        self.client = RemoteClient(self.transport, self.cfg, limits=LIMITS,
                                   max_health_age=10, clock=lambda: 1000)
        self.req = request()
        self.req["acceptance_criteria"][0]["text"] = "Returns the sum of its operands"
        self.raw = b"return a + b"
        artifact = self.req["artifacts"][0]
        self.path = artifact["relative_path"]
        artifact.update(size_bytes=len(self.raw), sha256=sha256(self.raw).hexdigest())
        self.req["submission"]["manifest_sha256"] = manifest_sha256(self.req["artifacts"])

    def close_server(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(2)

    def fake_ollama(self, path, payload, **kwargs):
        self.calls.append(path)
        if path == "/api/ps":
            return {"models": [{"name": MODEL, "digest": DIGEST, "context_length": 8192}]}
        return {"model": MODEL, "done": True, "done_reason": "stop",
                "prompt_eval_count": 10, "eval_count": 5,
                "message": {"role": "assistant", "content": json.dumps({
                    "status": "satisfied", "line": 1, "quote": "return a + b",
                    "reason": "Adds operands"})}}

    def inspect(self, mapping=None):
        return inspect_submission(self.req, {self.path: self.raw}, criterion_id="tests",
            artifact_path=self.path, approved_criteria={"tests": "Returns the sum of its operands"},
            expected_contract_id="python-module", expected_contract_version="1",
            required_artifacts_by_criterion={"tests": [self.path]} if mapping is None else mapping,
            adapter=self.client, limits=LIMITS, now=1000)

    def test_end_to_end_observation_is_revision_bound(self):
        row = self.inspect()
        self.assertEqual(row["observation"]["quote"], "return a + b")
        self.assertEqual(row["revision"], self.req["submission"]["revision"])
        self.assertEqual(row["contract_id"], "python-module")
        self.assertNotIn("verdict", row)
        self.assertEqual(self.calls.count("/api/chat"), 1)

    def test_nonzero_sampling_bound_across_http(self):
        cfg = replace(self.cfg, temperature=0.2)
        self.state.adapter.config = cfg
        self.client.config = cfg
        with patch.object(self.state.adapter, "_transport", wraps=self.fake_ollama) as send:
            row = self.inspect()
            self.assertEqual(row["temperature"], 0.2)
            chat = [call for call in send.call_args_list if call.args[0] == "/api/chat"]
            self.assertEqual(chat[0].args[1]["options"]["temperature"], 0.2)
        self.client.config = self.cfg
        with self.assertRaises(ValueError):
            self.inspect()
        self.client.config = replace(cfg, temperature=0.7)
        with self.assertRaisesRegex(ValueError, "identity or model"):
            self.inspect()

    def test_unapproved_mapping_rejected_before_network(self):
        with patch.object(self.transport, "request") as call:
            with self.assertRaises(ValueError):
                self.inspect(mapping={})
            call.assert_not_called()

    def test_health_clock_sampled_after_request(self):
        current = [1000]
        original = self.transport.request

        def crossing_second(path, payload=None):
            row = original(path, payload)
            current[0] = 1001
            row["checked_at"] = current[0]
            return row

        self.client.clock = lambda: current[0]
        with patch.object(self.transport, "request", side_effect=crossing_second):
            self.assertEqual(self.client.health()["checked_at"], 1001)

    def test_health_timeout_does_not_inherit_inference_budget(self):
        self.transport.timeout = 330
        import http.client
        original = http.client.HTTPConnection
        with patch("penny.qc.remote_transport.http.client.HTTPConnection",
                   wraps=original) as connection:
            self.client.health()
            self.assertEqual(connection.call_args.kwargs["timeout"], 5)
            self.inspect()
            self.assertEqual(connection.call_args.kwargs["timeout"], 330)

    def test_stale_health_blocks_inference(self):
        self.client.clock = lambda: 1011
        with self.assertRaisesRegex(RuntimeError, "stale"):
            self.inspect()
        self.assertNotIn("/api/chat", self.calls)

    def test_bad_credential_blocks_inference(self):
        self.transport._authorization = "Bearer wrong"
        with self.assertRaisesRegex(RuntimeError, "401"):
            self.inspect()
        self.assertNotIn("/api/chat", self.calls)

    def test_mismatched_review_response_rejected(self):
        original = self.transport.request
        def wrong(path, payload=None):
            row = original(path, payload)
            if path == "/v1/inspect":
                row["review_id"] = "00000000-0000-4000-8000-000000000002"
            return row
        with patch.object(self.transport, "request", side_effect=wrong):
            with self.assertRaisesRegex(ValueError, "identity or model"):
                self.inspect()

    def test_invented_source_response_rejected(self):
        original = self.transport.request
        def wrong(path, payload=None):
            row = original(path, payload)
            if path == "/v1/inspect":
                row["observation"]["quote"] = "return a - b"
            return row
        with patch.object(self.transport, "request", side_effect=wrong):
            with self.assertRaisesRegex(ValueError, "source line"):
                self.inspect()

    def test_execution_criterion_never_reaches_model(self):
        self.req["acceptance_criteria"][0]["text"] = "All tests pass"
        with patch.object(self.transport, "request") as call:
            with self.assertRaisesRegex(ValueError, "cannot be inspected"):
                inspect_submission(self.req, {self.path: self.raw}, criterion_id="tests",
                    artifact_path=self.path, approved_criteria={"tests": "All tests pass"},
                    expected_contract_id="python-module", expected_contract_version="1",
                    required_artifacts_by_criterion={},
                    required_checks_by_criterion={"tests": ["unit-tests"]},
                    adapter=self.client, limits=LIMITS, now=1000)
            call.assert_not_called()

    def test_no_arbitrary_route(self):
        with self.assertRaisesRegex(ValueError, "Unsupported"):
            self.transport.request("/api/pull", {})
