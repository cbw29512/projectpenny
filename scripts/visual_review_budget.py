"""Bounded routine review and one completed-response escalation.

Do not retry ambiguous transport failures: the server may still be running.
Durations reported by Ollama are nanoseconds; local wall time is seconds.
"""
import logging
from time import monotonic

logger=logging.getLogger(__name__)
FAST_TOKENS=1024
FAST_TIMEOUT=90
DEEP_TOKENS=4096
DEEP_TIMEOUT=300
METRICS=("prompt_eval_count","eval_count","load_duration","total_duration",
         "prompt_eval_duration","eval_duration")


def completed(reply, model):
    return (reply.get("done") is True and reply.get("model")==model
            and reply.get("done_reason") in ("stop","length")
            and isinstance(reply.get("message"),dict)
            and reply["message"].get("role")=="assistant"
            and not reply["message"].get("tool_calls"))


def metrics(reply,stage,elapsed,status):
    row={"stage":stage,"wall_seconds":round(elapsed,3),"status":status}
    for key in METRICS:
        value=reply.get(key)
        row[key]=value if type(value) is int and value>=0 else None
    return row


def review_with_budget(payload,request,parse,verify,record,*,fast=False):
    """Escalate only a finished but incomplete or uncertain observation."""
    try:
        stages=("routine","escalated") if fast else ("baseline",)
        for stage in stages:
            routine=stage=="routine"
            body={**payload,"options":{**payload["options"],
                                      "num_predict":FAST_TOKENS if routine else DEEP_TOKENS}}
            if routine:
                body["think"]=False
                body["messages"]=[{**body["messages"][0],"content":
                    body["messages"][0]["content"]+
                    " Keep each observation to one concrete short sentence. "
                    "Use a concise correction only for actual defects."},*body["messages"][1:]]
            elif stage=="escalated":
                body["think"]=True
            start=monotonic()
            reply={}
            status="transport_failed"
            try:
                reply=request(body,FAST_TIMEOUT if routine else DEEP_TIMEOUT)
                status="unverified_response"
                verify()
                status="invalid_response"
                try:
                    observation=parse(reply)
                except (ValueError,KeyError,TypeError):
                    if routine and completed(reply,payload["model"]):
                        status="escalate_incomplete"
                        continue
                    raise
                if routine and any(c["status"]=="blocked" for c in observation["criteria"].values()):
                    status="escalate_uncertain"
                    continue
                status="observed"
                return observation
            finally:
                result=metrics(reply,stage,monotonic()-start,status)
                logger.info("Visual QC %s",result)
                if record is not None:
                    record(result)
        raise RuntimeError("No complete visual observation")
    except Exception:
        logger.exception("Budgeted visual QC stopped; no verdict inferred")
        raise
