"""Offline protocol tests; transport fixtures do not prove physical execution."""
from copy import deepcopy
from dataclasses import replace
import unittest

from penny.qc.adapter_config import AdapterConfig
from penny.runtime.research_exchange import make_request, execute_request, validate_response
from penny.runtime.research_inference import ResearchInference, proposal_schema
from penny.runtime.proposal_source_review import PROPOSAL_FIELDS


class ResearchExchangeTests(unittest.TestCase):
    def setUp(self):
        self.config = AdapterConfig("fixture", "a"*64, 65536, None,
                                    20000, 4096, 2097152, 300)
        self.calls = []
        self.reply = {"model": "fixture", "done": True, "done_reason": "stop",
                      "prompt_eval_count": 100, "eval_count": 12,
                      "message": {"role": "assistant", "content": "Untrusted proposal"}}
        self.inventory = [{"name": "fixture", "digest": "a"*64, "context_length": 65536}]
        self.executor = ResearchInference(self.config, transport=self.transport)

    def transport(self, path, payload, **kwargs):
        self.calls.append((path, payload))
        if path == "/api/ps":
            return {"models": deepcopy(self.inventory)}
        self.assertEqual(path, "/api/chat")
        self.assertEqual(set(payload), {"model", "stream", "keep_alive", "messages", "options", "format"})
        self.assertEqual(payload["format"], proposal_schema())
        self.assertEqual(payload["options"], {"num_ctx": 65536, "num_predict": 4096,
                                               "temperature": 0.0})
        return deepcopy(self.reply)

    def request(self):
        return make_request(self.config, "Synthetic proposal prompt", max_result_bytes=1000)

    def test_exact_exchange(self):
        request = self.request()
        response = execute_request(self.executor, request)
        result = validate_response(self.config, request, response)
        self.assertEqual(result.content, "Untrusted proposal")
        self.assertEqual(result.input_tokens, 100)
        self.assertEqual([path for path, _ in self.calls], ["/api/ps", "/api/chat", "/api/ps"])
        self.assertEqual(self.calls[1][1]["messages"],
                         [{"role": "user", "content": request["prompt"]}])
        self.assertNotIn("authority", response)

    def test_structured_candidate_disables_thinking_and_preserves_schema(self):
        config = replace(self.config, think=False)
        def transport(path, payload, **kwargs):
            if path == "/api/chat":
                self.assertIs(payload["think"], False)
                schema = payload["format"]
                self.assertEqual(schema["required"], ["proposal", "research_claims"])
                self.assertFalse(schema["additionalProperties"])
                proposal = schema["properties"]["proposal"]
                self.assertEqual(set(proposal["required"]), set(PROPOSAL_FIELDS))
                self.assertFalse(proposal["additionalProperties"])
                self.assertTrue(all(row == {"type": "string"}
                                    for row in proposal["properties"].values()))
                claims = schema["properties"]["research_claims"]
                self.assertEqual(claims["type"], "array")
                self.assertEqual(claims["items"]["required"], ["source_id", "quote"])
                self.assertFalse(claims["items"]["additionalProperties"])
                self.assertEqual(payload["options"]["num_predict"], 4096)
                self.assertNotIn("tools", payload)
                return deepcopy(self.reply)
            return self.transport(path, payload, **kwargs)
        request = make_request(config, "Synthetic proposal", max_result_bytes=1000)
        result = validate_response(config, request, execute_request(
            ResearchInference(config, transport=transport), request))
        self.assertEqual(result.content, self.reply["message"]["content"])

    def test_fresh_request_cannot_accept_old_response(self):
        request = self.request()
        response = execute_request(self.executor, request)
        with self.assertRaisesRegex(ValueError, "does not bind"):
            validate_response(self.config, self.request(), response)

    def test_tampered_request_or_response_refused(self):
        request = self.request()
        response = execute_request(self.executor, request)
        changed = dict(request, prompt="Different proposal")
        with self.assertRaisesRegex(ValueError, "does not bind"):
            validate_response(self.config, changed, response)
        for fields in ({"output_tokens": 4097}, {"input_tokens": True},
                       {"content": "x"*1001}, {"content": ""}):
            altered = deepcopy(response)
            altered["result"].update(fields)
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                validate_response(self.config, request, altered)

    def test_foreign_model_config_and_tool_fields_rejected_before_inference(self):
        request = make_request(replace(self.config, model_digest="b"*64),
                               "Foreign model", max_result_bytes=1000)
        with self.assertRaises(ValueError):
            execute_request(self.executor, request)
        with self.assertRaises(ValueError):
            execute_request(self.executor, dict(self.request(), tools=["shell"]))
        self.assertEqual(self.calls, [])

    def test_incomplete_or_tool_call_result_not_delivered(self):
        for reply in ({"done_reason": "length"}, {"model": "other"},
                      {"message": {"role": "assistant", "content": "x", "tool_calls": [{}]}}):
            original = self.reply
            self.reply = dict(original, **reply)
            with self.subTest(reply=reply), self.assertRaises(ValueError):
                execute_request(self.executor, self.request())
            self.reply = original

    def test_token_exhaustion_reports_exact_stage_without_accepting_partial_content(self):
        self.reply["done_reason"] = "length"
        self.reply["message"]["content"] = "private-partial-output"
        with self.assertLogs("penny.runtime.research_inference", level="WARNING") as logs:
            with self.assertRaisesRegex(ValueError, "Incomplete"):
                execute_request(self.executor, self.request())
        self.assertIn("output-token-limit", logs.output[0])
        self.assertNotIn("private-partial-output", logs.output[0])
        self.assertEqual([path for path, _ in self.calls], ["/api/ps", "/api/chat"])

    def test_residency_loss_after_inference_refused(self):
        def changed(path, payload, **kwargs):
            response = self.transport(path, payload, **kwargs)
            if path == "/api/chat":
                self.inventory[0]["digest"] = "b"*64
            return response
        executor = ResearchInference(self.config, transport=changed)
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            execute_request(executor, self.request())
