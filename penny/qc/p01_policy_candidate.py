"""Build the prospective P01 policy from explicit trusted deployment inputs.

Pure candidate assembly only. Never generates credentials, selects a model,
writes the protected policy, changes a native card or authorizes production.
"""
from base64 import b64encode
from dataclasses import asdict
from hashlib import sha256
import logging

from .common import ValidationLimits, canonical_bytes, exact_object
from .adapter_config import AdapterConfig
from .p01_edition import LIVE_P01_TASK
from .p01_web_contract import CONTRACT_ID, CONTRACT_VERSION, PATHS, CHECKS, CRITERIA, EXECUTION, SEMANTIC
from .p01_web_baseline import SOURCE, CANDIDATE, MANIFEST
from .p01_reviewed_tests import APPROVED_CODE, TEST, EXTRACTOR
from .p01_scripture_check import verify_reference
from .bound_runtime_policy import validate_policy

logger = logging.getLogger(__name__)
SOURCE_SHA = "f642020916e5036e12fbc48547cb8e3d1f6718655c9db9ce57c3b4cd656322a6"
COMPARISON_SHA = "c9f540ae6d6f6889b375d8b9ed233813f7af9c5b1a0394c988a82638ae48617e"
KINDS = {SOURCE:"source",CANDIDATE:"build-output",MANIFEST:"document",
         TEST:"test",EXTRACTOR:"source","reports/P01-verification.md":"document"}


def prepare_candidate(*, deployment, artifacts, comparison, source, credential_sha256,
                      policy_root):
    """Construct only the fixed approved prospective P01 scope.

    Deployment inputs must originate from the owner/reviewer, not task text.
    Readiness, independent model acceptance and containment are separate gates.
    """
    try:
        exact_object(deployment, ("db","workspace","archive_root","log_root","receipt_root",
                     "good_root","limits","model","principal","correction_limit"),
                     "P01 deployment inputs")
        limits = ValidationLimits(**deployment["limits"])
        model = AdapterConfig(**deployment["model"])
        if set(artifacts)!=PATHS or any(type(raw) is not bytes or not raw
                                      or len(raw)>limits.max_file_bytes for raw in artifacts.values()):
            raise ValueError("Incomplete or oversized actual P01 artifact inventory")
        if sum(map(len,artifacts.values()))>limits.max_total_bytes:
            raise ValueError("P01 artifacts exceed approved package limit")
        if artifacts[SOURCE]!=source or sha256(source).hexdigest()!=SOURCE_SHA:
            raise ValueError("Approved WEB source bytes changed")
        verify_reference(comparison,COMPARISON_SHA)
        for name,key in APPROVED_CODE.items():
            if sha256(artifacts[name]).hexdigest()!=key:
                raise ValueError("Reviewed P01 script changed")
        if len(artifacts["reports/P01-verification.md"])>model.max_prompt_bytes:
            raise ValueError("Verification report exceeds approved reviewer input budget")
        row = {"schema":"penny.native-remote-policy/v1","board":"penny-business",
               "task_id":LIVE_P01_TASK,"db":deployment["db"],
               "submission":{"board":"penny-business","producer_profile":"penny",
                   "reviewer_profile":"qc","workspace":deployment["workspace"],
                   "archive_root":deployment["archive_root"],"approved_paths":sorted(PATHS),
                   "contract_id":CONTRACT_ID,"contract_version":CONTRACT_VERSION,
                   "criteria":[list(pair) for pair in CRITERIA]},
               "review":{"board":"penny-business","reviewer_profile":"qc",
                   "worker_id":"nucbox-qc","correction_limit":deployment["correction_limit"],
                   "good_workspace":None},
               "limits":asdict(limits),"review_policy":{"required_check_ids":sorted(CHECKS),
                   "semantic_map":SEMANTIC,"execution_map":EXECUTION,"model":asdict(model),
                   "principal":deployment["principal"]},
               "reference":{"source":b64encode(source).decode("ascii"),"source_sha256":SOURCE_SHA,
                   "comparison":b64encode(comparison).decode("ascii"),
                   "comparison_sha256":COMPARISON_SHA},
               "artifact_kinds":KINDS,"log_root":deployment["log_root"],
               "receipt_root":deployment["receipt_root"],"good_root":deployment["good_root"],
               "remote":{"credential_sha256":credential_sha256}}
        validate_policy(row,LIVE_P01_TASK,root=policy_root)
        return canonical_bytes(row)
    except Exception as exc:
        logger.warning("P01 policy candidate refused (%s)",type(exc).__name__)
        raise
