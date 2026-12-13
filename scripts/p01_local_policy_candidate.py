"""Exact P01 local reviewer configuration and route-only policy transformation."""
import logging

logger = logging.getLogger(__name__)
TASK = "t_15b3dc44"
REV = "dec38d93c8d34627f877c9ca843714fb0b4ab613"
OLD = {"model":"gpt-oss:20b","model_digest":"f38aa0c53da5f8c49d08c43a99df24ff53167fe68e24664a7777288e7656fdfe",
       "context":8192,"think":"high","max_prompt_bytes":16384,"max_output_tokens":4096,
       "max_response_bytes":2097152,"timeout_seconds":300,"temperature":0.2}
# Exact owner-reviewed representative text diagnostic (PR #27 comment 7572187817).
LOCAL = {"model":"penny:latest","model_digest":"f59c825126ddacf12ae0401b494080c9905982f22715cc887a40dbfb2c87ac70",
         "context":131072,"think":None,"max_prompt_bytes":16384,"max_output_tokens":2048,
         "max_response_bytes":2097152,"timeout_seconds":300,"temperature":0.0}


def candidate(raw, *, root, runtime, parse, encode):
    """Preserve all contract, evidence and deterministic principal fields."""
    try:
        row = parse(raw)
        original = runtime.validate_policy(row, TASK, root=root)
        if (original.submission.contract_id, original.submission.contract_version) != ("p01-web-source-baseline","2"):
            raise ValueError("Unexpected P01 contract")
        if (row["schema"],row["review"]["worker_id"],row["review_policy"]["model"]) == (
                "penny.native-policy/v1","qc",LOCAL) and original.remote is None:
            return raw, original
        if (row["schema"] != "penny.native-remote-policy/v1"
                or row["review"]["worker_id"] != "nucbox-qc"
                or row["review_policy"]["model"] != OLD or original.remote is None):
            raise ValueError("Existing reviewer policy differs from observed baseline")
        del row["remote"]
        row["schema"] = "penny.native-policy/v1"
        row["review"]["worker_id"] = "qc"
        row["review_policy"]["model"] = dict(LOCAL)
        desired = runtime.validate_policy(row,TASK,root=root)
        return encode(row), desired
    except Exception as exc:
        logger.error("Local reviewer candidate refused (%s)",type(exc).__name__)
        raise

