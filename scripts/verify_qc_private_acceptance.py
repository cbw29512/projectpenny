"""Recompute a private QC examination from its frozen owner-reviewed inputs.

This checks recorded evidence, not the truth of its origin. It grants no
activation authority and never runs a model or writes a production policy.
"""
import argparse
from dataclasses import asdict
from hashlib import sha256
import json
import logging
import math
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from penny.qc.activation_gate import runtime_fingerprint
from penny.qc.common import canonical_bytes, canonical_sha256, exact_object
from penny.qc.ollama_transport import strict_json
from penny.qc.semantic_adapter import SYSTEM
from penny.qc.semantic_exam import score, summarize, schema_fingerprint
from penny.qc.semantic_response import parse_observation
from penny.qc.staged_semantic_exam import staged_config
from qc_private_acceptance_cases import load_cases

logger=logging.getLogger(__name__)
MAX_REPORT=2*1024*1024


def same(a,b):
    return canonical_bytes(a)==canonical_bytes(b)


def verify(path,config,cases,packet_sha,runtime_root):
    """Fail closed on missing cases, false counters, invalid or ungrounded results."""
    try:
        with Path(path).open("rb") as stream:
            raw=stream.read(MAX_REPORT+1)
        if not raw or len(raw)>MAX_REPORT or not raw.endswith(b"\n"):
            raise ValueError("Incomplete private result")
        rows=[strict_json(line) for line in raw.decode("utf-8").splitlines()]
        expected={"event":"start","schema":"penny.qc-private-result/v1",
            "packet_sha256":packet_sha,"config":asdict(config),
            "prompt_sha256":canonical_sha256(SYSTEM),
            "schema_sha256":schema_fingerprint(cases),
            "runtime_sha256":runtime_fingerprint(runtime_root),
            "count":len(cases),"production_authorized":False}
        if len(rows)!=len(cases)+2 or not same(rows[0],expected):
            raise ValueError("Private result identity differs")
        checked=[]
        for case,row in zip(cases,rows[1:-1]):
            exact_object(row,("event","valid","grounded","correct","critical_accept",
                "expected","category","status","line","quote","reason","prompt_tokens",
                "output_tokens","case_id","expected_line","elapsed_seconds"),"private case result")
            identity={"event":"case","case_id":case.case_id,"category":case.category,
                      "expected":case.status,"expected_line":case.line}
            if any(not same(row[key],value) for key,value in identity.items()):
                raise ValueError("Private case identity differs")
            observation=parse_observation(canonical_bytes({k:row[k] for k in
                ("status","line","quote","reason")}).decode(),case.artifact.splitlines())
            derived=score(case,{"observation":observation})
            if any(not same(row[key],value) for key,value in derived.items()):
                raise ValueError("Private case score differs from evidence")
            p,o,t=(row[k] for k in ("prompt_tokens","output_tokens","elapsed_seconds"))
            if (type(p) is not int or type(o) is not int or p<0 or o<0
                    or o>config.max_output_tokens or p+o>config.context
                    or type(t) not in (int,float) or not math.isfinite(t) or t<0):
                raise ValueError("Invalid private result budgets")
            checked.append(derived)
        summary=summarize(checked,len(cases))
        summary.update(all_cases_correct=summary["correct"]==len(cases),
            production_authorized=False,independent_owner_review_required=True)
        if not same(rows[-1],{"event":"summary",**summary}):
            raise ValueError("Private summary differs from verified case scores")
        if not summary["all_cases_correct"] or not summary["diagnostic_gate_pass"]:
            raise ValueError("Private examination did not pass")
        return {"schema":"penny.qc-private-verification/v1",
                "report_sha256":sha256(raw).hexdigest(),"packet_sha256":packet_sha,
                "runtime_sha256":expected["runtime_sha256"],"summary":summary,
                "production_authorized":False}
    except Exception as exc:
        logger.warning("Private QC report refused (%s)",type(exc).__name__)
        raise


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("config","credential","cases","case-sha256","report"):
        parser.add_argument("--"+name,required=True)
    args=parser.parse_args()
    try:
        cfg=staged_config(args.config,args.credential)
        cases,packet_sha=load_cases(args.cases,args.case_sha256,cfg)
        print(json.dumps(verify(args.report,cfg,cases,packet_sha,
            Path(__file__).resolve().parents[1]/"penny/qc"),sort_keys=True))
        return 0
    except Exception:
        return 1


if __name__=="__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
