"""Explicit prospective contract; does not modify historical P01 acceptance."""
from .p01_edition import LIVE_P01_TASK, LIVE_P01_PATHS
from .p01_native_check import CHECK_ID, BASELINE_CHECK_ID, REVIEWED_TEST_ID
from .p01_reviewed_tests import INPUTS

CONTRACT_ID = "p01-web-source-baseline"
CONTRACT_VERSION = "2"
PATHS = LIVE_P01_PATHS | INPUTS
CHECKS = frozenset({CHECK_ID, BASELINE_CHECK_ID, REVIEWED_TEST_ID})
CRITERIA = (
    ("web-source", "Genesis 1:1-31 exactly matches the approved unchanged WEB publisher "
                   "source and independent verse comparison; source manifest and footnote "
                   "exclusion are correct."),
    ("validation", "All seven reviewed deterministic validation tests actually execute "
                   "and pass without skips or changes to the approved inputs."),
    ("documentation", "The verification report documents the WEB source, actual validation "
                      "results and historical crossword compatibility as unresolved, "
                      "without asserting a historical edition match."),
)
EXECUTION = {"web-source":[CHECK_ID,BASELINE_CHECK_ID],"validation":[REVIEWED_TEST_ID]}
SEMANTIC = {"documentation":["reports/P01-verification.md"]}


def is_web_baseline(lane):
    return (lane.contract_id,lane.contract_version)==(CONTRACT_ID,CONTRACT_VERSION)


def validate_web_contract(policy, lane, task_id, reference):
    if (task_id!=LIVE_P01_TASK or lane.approved_paths!=PATHS or lane.criteria!=CRITERIA
            or policy.required_check_ids!=CHECKS or policy.execution_map!=EXECUTION
            or policy.semantic_map!=SEMANTIC or reference is None
            or reference.owner_key is not None or reference.owner_key_sha256 is not None):
        raise ValueError("Prospective WEB contract requires exact independent coverage")
