"""Offline diagnostic checks; no model inference or physical network."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from hashlib import sha256

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import qualify_research_result as probe
from penny.qc.adapter_config import AdapterConfig
from penny.runtime.research_inference import ResearchResult, proposal_schema
from penny.qc.common import canonical_sha256
from penny.runtime.proposal_source_review import PROPOSAL_FIELDS


class ResearchResultTests(unittest.TestCase):
    def test_failed_review_keeps_exact_response(self):
        with TemporaryDirectory() as folder:
            output=Path(folder)/"report.jsonl"
            cfg=AdapterConfig("fixture","a"*64,65536,None,20000,4096,2097152,300)
            body=b"Fixture source"
            snapshot={"source_id":"qualification","url":"https://example.org/",
                      "captured_at":1000,"sha256":sha256(body).hexdigest(),
                      "content":body.decode()}
            proposal=dict.fromkeys(PROPOSAL_FIELDS,"Concise test")
            proposal["limitations"]=["Invalid array"]
            raw=json.dumps({"proposal":proposal,"research_claims":[
                {"source_id":"qualification","quote":body.decode()}]})
            with patch.object(probe,"retrieve",return_value=(snapshot,"text/plain",body)), \
                 patch.object(probe,"exchange",return_value=ResearchResult(raw,100,50)) as infer, \
                 patch.object(probe,"time",return_value=1001):
                result=probe.run(cfg,None,output)
                self.assertEqual(result["status"],"failed")
                rows=[json.loads(line) for line in output.read_text().splitlines()]
                self.assertEqual(rows[0]["config"]["model"],cfg.model)
                self.assertEqual(rows[0]["schema_sha256"],canonical_sha256(proposal_schema()))
                self.assertEqual(rows[0]["schema_sha256"],result["schema_sha256"])
                self.assertEqual(rows[2]["event"],"prompt")
                self.assertEqual(rows[3]["content"],raw)
                self.assertEqual(rows[4]["result"]["status"],"failed")
                self.assertFalse(result["production_authorized"])
                with self.assertRaises(FileExistsError):
                    probe.run(cfg,None,output)
                infer.assert_called_once()
