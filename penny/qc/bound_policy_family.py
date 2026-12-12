"""Decode the exact approved review family and reference, without admission."""
import base64
import logging

from .adapter_config import AdapterConfig
from .p01_edition import LIVE_P01_TASK
from .p01_native_check import P01Reference
from .p01_review_worker import P01ReviewPolicy
from .text_review_worker import TextReviewPolicy
from .web_review_worker import WebReviewPolicy

logger = logging.getLogger(__name__)


def decode_review_family(row, task_id, *, schema, web_schema, brief_schema):
    try:
        policy = dict(row["review_policy"])
        policy["required_check_ids"] = frozenset(policy["required_check_ids"])
        policy["model"] = AdapterConfig(**policy["model"])
        is_text = brief_schema or schema in ("penny.native-text-policy/v1","penny.native-remote-text-policy/v1")
        if web_schema:
            policy = WebReviewPolicy(**policy)
            reference = row["reference"]
        elif is_text:
            if task_id == LIVE_P01_TASK:
                raise ValueError("P01 cannot use text-only contract")
            policy = TextReviewPolicy(**policy)
            reference = row["reference"]
        else:
            policy = P01ReviewPolicy(**policy)
            reference = dict(row["reference"])
            for field in ("source", "comparison"):
                reference[field] = base64.b64decode(reference[field], validate=True)
            if reference.get("owner_key") is not None:
                reference["owner_key"] = base64.b64decode(reference["owner_key"], validate=True)
            reference = P01Reference(**reference)
        return policy, reference, is_text
    except Exception as exc:
        logger.warning("Native review family decoding refused (%s)", type(exc).__name__)
        raise
