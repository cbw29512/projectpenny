"""Check exact structured-output transport contract without changing other requests."""
import json
import unittest
from unittest.mock import patch
from uuid import uuid4

from penny.brain.sticker_format import PROMPT, recovery_format
from penny.brain.transport import exchange


def recovery_request():
    return PROMPT+json.dumps({"parent":str(uuid4()),"sha256":"a"*64,
        "failed_task":str(uuid4()),"failed_sha256":"b"*64,
        "errors":["lines_must_be_array","phrase_length"]},separators=(",",":"))


class RecoveryFormatTests(unittest.TestCase):
    def test_fixed_schema_is_fresh_and_restricted(self):
        request=recovery_request()
        schema=recovery_format(request)
        self.assertFalse(schema["additionalProperties"])
        stickers=schema["properties"]["stickers"]
        self.assertEqual((stickers["minItems"],stickers["maxItems"]),(6,6))
        lines=stickers["items"]["properties"]["lines"]
        self.assertEqual(lines["type"],"array")
        self.assertEqual((lines["minItems"],lines["maxItems"]),(1,1))
        self.assertEqual(lines["items"]["maxLength"],18)
        schema["properties"].clear()
        self.assertIn("stickers",recovery_format(request)["properties"])
        self.assertIsNone(recovery_format("Return JSON"))
        self.assertIsNone(recovery_format(PROMPT+"{}"))
        self.assertIsNone(recovery_format({"task":request,"format":{"type":"string"}}))
        self.assertIsNone(recovery_format(request.replace('"sha256"','"format"')))

    def test_rejects_ambiguous_or_unrecognized_diagnostics(self):
        request=recovery_request()
        data=json.loads(request[len(PROMPT):])
        for errors in (["unknown_error"],["quality_or_originality"],
                       ["phrase_length","lines_must_be_array"],
                       ["phrase_length","phrase_length"],[]):
            self.assertIsNone(recovery_format(PROMPT+json.dumps(data|{"errors":errors})))
        self.assertIsNone(recovery_format(PROMPT+json.dumps(
            data|{"failed_task":data["parent"]})))
        self.assertIsNone(recovery_format(request[:-1]+',"errors":["phrase_length"]}'))
        self.assertIsNotNone(recovery_format(PROMPT+json.dumps(
            data|{"errors":["invalid_title"]})))

    @patch("penny.brain.transport.http.client.HTTPConnection")
    def test_ollama_receives_schema_only_for_recovery(self,connection):
        response=connection.return_value.getresponse.return_value
        response.status=200
        response.read.return_value=json.dumps({"done":True,"done_reason":"stop",
            "message":{"role":"assistant","content":"{}"}}).encode()
        request=recovery_request()
        # Even malformed returned text remains draft evidence for app validation.
        self.assertEqual(exchange(request),"{}")
        payload=json.loads(connection.return_value.request.call_args.args[2])
        self.assertEqual(payload["format"],recovery_format(request))
        self.assertEqual(payload["options"]["temperature"],0)
        self.assertEqual(payload["options"]["num_predict"],512)
        self.assertEqual(payload["model"],"qwen3:14b")
        self.assertNotIn("tools",payload)
        self.assertEqual(exchange("Ordinary community question"),"{}")
        payload=json.loads(connection.return_value.request.call_args.args[2])
        self.assertNotIn("format",payload)
        self.assertNotIn("temperature",payload)
        self.assertEqual(payload["options"]["num_predict"],512)
