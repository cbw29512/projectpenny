"""Independent private acceptance recomputation; synthetic records only."""
from dataclasses import asdict
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

from penny.qc.activation_gate import runtime_fingerprint
from penny.qc.adapter_config import AdapterConfig
from penny.qc.common import canonical_sha256
from penny.qc.semantic_adapter import SYSTEM
from penny.qc.semantic_exam import score, summarize, schema_fingerprint
from penny.qc.semantic_exam_cases import Case

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
from verify_qc_private_acceptance import verify


class PrivateReportVerificationTests(unittest.TestCase):
    def setUp(self):
        self.cfg=AdapterConfig("fixture","a"*64,8192,"high",16384,4096,65536,30,0.2)
        self.cases=tuple(Case(str(i),"bible-puzzles","Declared value is correct.",
                         "Value is correct.", "satisfied",1,False) for i in range(12))
        self.runtime=ROOT/"penny/qc"
        self.packet="b"*64
        self.rows=[{"event":"start","schema":"penny.qc-private-result/v1",
            "packet_sha256":self.packet,"config":asdict(self.cfg),
            "prompt_sha256":canonical_sha256(SYSTEM),
            "schema_sha256":schema_fingerprint(self.cases),
            "runtime_sha256":runtime_fingerprint(self.runtime),
            "count":len(self.cases),"production_authorized":False}]
        checked=[]
        for case in self.cases:
            observation={"status":"satisfied","line":1,"quote":"Value is correct.",
                         "reason":"The declared value is correct."}
            row=score(case,{"observation":observation})
            checked.append(row)
            self.rows.append({"event":"case",**row,"case_id":case.case_id,
                "expected_line":case.line,"prompt_tokens":10,"output_tokens":10,
                "elapsed_seconds":0.1})
        self.rows.append({"event":"summary",**summarize(checked,len(self.cases)),
            "all_cases_correct":True,"production_authorized":False,
            "independent_owner_review_required":True})

    def verify(self):
        with TemporaryDirectory() as folder:
            p=Path(folder)/"result.jsonl"
            p.write_text("".join(json.dumps(row)+"\n" for row in self.rows),encoding="utf-8")
            return verify(p,self.cfg,self.cases,self.packet,self.runtime)

    def test_complete_report_does_not_authorize(self):
        report=self.verify()
        self.assertEqual(report["summary"]["correct"],12)
        self.assertFalse(report["production_authorized"])

    def test_score_or_quote_tampering_refused(self):
        self.rows[1]["correct"]=False
        with self.assertRaises(ValueError):
            self.verify()
        self.rows[1]["correct"]=True
        self.rows[1]["quote"]="Invented evidence"
        with self.assertRaises(ValueError):
            self.verify()

    def test_missing_case_and_false_summary_refused(self):
        original=self.rows.pop(1)
        with self.assertRaises(ValueError):
            self.verify()
        self.rows.insert(1,original)
        self.rows[-1]["correct"]=13
        with self.assertRaises(ValueError):
            self.verify()


if __name__=="__main__":
    unittest.main()
