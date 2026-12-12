"""Diagnose malformed final answers on one frozen private acceptance case.

No response repair, retry-to-pass, production authority or exam score replacement.
All scheduled trials are retained separately from the original examination.
"""
import argparse
import json
import logging
import os
from pathlib import Path
import sys
from time import monotonic

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from penny.qc.semantic_adapter import SemanticAdapter, schema_for_lines, INDEXED_SCHEMA
from penny.qc.semantic_exam import score
from penny.qc.staged_semantic_exam import staged_config, exclusive_transport
from penny.qc.exam_runner import emit
from qc_private_acceptance_cases import load_cases

logger=logging.getLogger(__name__)


def diagnose(cfg,case,stream,*,transport=None):
    """Three predeclared trials at the unchanged qualified settings."""
    guarded=exclusive_transport(cfg) if transport is None else exclusive_transport(cfg,transport)
    emit(stream,{"event":"start","schema":"penny.qc-private-diagnostic/v1",
        "case_id":case.case_id,"trials":3,"qualification_report":False,
        "indexed_evidence_schema":schema_for_lines(case.artifact.splitlines())==INDEXED_SCHEMA})
    for trial in range(1,4):
        captured={}
        def capture(path,payload=None,**kwargs):
            reply=guarded(path,payload,**kwargs)
            if path=="/api/chat":
                captured["completion"]={k:reply.get(k) for k in
                    ("model","done","done_reason","prompt_eval_count","eval_count")}
                message=reply.get("message")
                answer=message.get("content") if type(message) is dict else None
                captured["raw_final_answer"]=answer if type(answer) is str and len(answer.encode("utf-8"))<=8192 else None
            return reply
        adapter=SemanticAdapter(cfg,capture,exclusive_residency=True)
        started=monotonic()
        try:
            result=score(case,adapter.inspect(case.criterion,case.artifact.encode("utf-8")))
        except (ValueError,TypeError,KeyError,AttributeError,UnicodeError) as exc:
            adapter._check_resident()
            result={"valid":False,"correct":False,"error":type(exc).__name__}
            if isinstance(exc,json.JSONDecodeError):
                result.update(json_error_position=exc.pos,json_error_line=exc.lineno,
                              json_error_column=exc.colno)
        row={"event":"trial","trial":trial,"case_id":case.case_id,
             "result":result,"elapsed_seconds":round(monotonic()-started,3),**captured,
             "production_authorized":False}
        emit(stream,row)
        # Private final answers stay in the owner-only local evidence file.
        print(json.dumps({"trial":trial,"valid":result["valid"],"correct":result["correct"],
                          "error":result.get("error"),"completion":captured.get("completion"),
                          "json_error_position":result.get("json_error_position")}),flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("config","credential","cases","case-sha256","case-id","output"):
        parser.add_argument("--"+name,required=True)
    args=parser.parse_args()
    try:
        os.umask(0o077)
        cfg=staged_config(args.config,args.credential)
        cases,_=load_cases(args.cases,args.case_sha256,cfg)
        selected=[c for c in cases if c.case_id==args.case_id]
        if len(selected)!=1:
            raise ValueError("Exact private case identity required")
        with Path(args.output).open("x",encoding="utf-8") as stream:
            diagnose(cfg,selected[0],stream)
        return 0
    except Exception as exc:
        logger.error("Private diagnostic stopped (%s)",type(exc).__name__)
        return 1


if __name__=="__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
