"""Long-document evidence selection without model transcription or verdict repair."""
import json
import unittest

from penny.qc.adapter_config import AdapterConfig
from penny.qc.semantic_adapter import (
    SemanticAdapter, INDEXED_SCHEMA, SYSTEM, SOURCE_INSTRUCTIONS, INDEXED_INSTRUCTIONS,
    schema_for_lines,
)
from penny.qc.semantic_response import parse_indexed_observation
from penny.qc.semantic_exam_suites import SUITES, select_fixtures


class IndexedEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.lines = ["Header", "    Exact text: a; b."] + [""] + [
            "Other record " + str(i) for i in range(34)]
        self.reply = {"status":"satisfied","line":2,"reason":"The exact text is present."}

    def parse(self):
        return parse_indexed_observation(json.dumps(self.reply),self.lines)

    def test_host_resolves_exact_line_including_whitespace(self):
        row = self.parse()
        self.assertEqual(row["quote"],self.lines[1])
        self.assertEqual(row["line"],2)
        self.assertEqual(row["status"],"satisfied")

    def test_invalid_line_and_extra_quote_rejected(self):
        for number in (True,0,-1,3,999,None,"2"):
            with self.subTest(number=number):
                self.reply["line"]=number
                with self.assertRaises(ValueError):
                    self.parse()
        self.reply.update(line=2,quote="invented text")
        with self.assertRaises(ValueError):
            self.parse()

    def test_blocked_and_bad_json(self):
        self.reply.update(status="blocked",line=None)
        self.assertEqual(self.parse()["quote"],"")
        self.reply["line"]=2
        with self.assertRaises(ValueError):
            self.parse()
        with self.assertRaises(ValueError):
            parse_indexed_observation('{"status":"satisfied",',self.lines)

    def test_adapter_sends_full_document_and_new_schema(self):
        cfg=AdapterConfig("fixture","a"*64,8192,"high",16384,4096,65536,30,0.2)
        calls=[]
        def transport(path,payload=None,**kwargs):
            if path=="/api/ps":
                return {"models":[{"name":cfg.model,"digest":cfg.model_digest,
                                  "context_length":cfg.context}]}
            calls.append(payload)
            return {"model":cfg.model,"done":True,"done_reason":"stop",
                    "prompt_eval_count":100,"eval_count":20,
                    "message":{"role":"assistant","content":json.dumps(self.reply)}}
        result=SemanticAdapter(cfg,transport,exclusive_residency=True).inspect(
            "Does the artifact contain the exact text?", "\n".join(self.lines).encode())
        self.assertEqual(result["observation"]["quote"],self.lines[1])
        self.assertEqual(len(calls),1)
        payload=calls[0]
        self.assertEqual(payload["format"],INDEXED_SCHEMA)
        self.assertEqual(payload["messages"][0]["content"],
                         SYSTEM.replace(SOURCE_INSTRUCTIONS,INDEXED_INSTRUCTIONS))
        self.assertEqual([r["text"] for r in json.loads(payload["messages"][1]["content"])["lines"]],
                         self.lines)
        self.assertNotIn("quote",payload["format"]["properties"])

    def test_public_suites_remain_on_original_short_protocol(self):
        for suite in SUITES:
            for case in select_fixtures(suite):
                with self.subTest(case=case.case_id):
                    schema=schema_for_lines(case.artifact.splitlines())
                    self.assertIn("enum",schema["properties"]["quote"])


if __name__=="__main__":
    unittest.main()
