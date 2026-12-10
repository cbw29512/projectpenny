"""The existing held calculator card's complete executable acceptance contract.

No new product scope: preserve the card's original HTML, Node suite, report,
business example, scoped accessibility/layout audit and experiment outcome.
Reviewer receipts retain independent browser evidence; producer prose is not
a substitute for executed checks. Role rules remain owner-managed.
"""
from copy import deepcopy
import logging

from .archived_browser_comparison import CHECK_MODES, FUNCTIONAL_CHECK, LAYOUT_CHECK
from .calculator_suite import PATHS

logger = logging.getLogger(__name__)
TASK = "t_195fa06f"
NODE_CHECK = "calculator-existing-node-suite"
REFERENCE = {"schema":"penny.profit-web-reference/v2","path":"index.html"}
CHECKS = frozenset(CHECK_MODES) | {NODE_CHECK}
_CONTRACT = {
    "contract_id":"digital-product-profit-calculator",
    "contract_version":"2",
    "criteria":[
        ["business-math","Correct selling price, units, orders, percentage and per-order fees, expenses, gross revenue, profit, margin and zero revenue behavior; standard example yields $1000 revenue, $120 fees, $780 profit and 78% margin."],
        ["responsive-accessible-controls","At mobile and desktop viewports, controls and results are visible without horizontal overflow; interactive controls have accessible names and are reachable by keyboard."],
        ["existing-regressions","Preserve the existing approved test.js and pass its 18 named Node regression cases including input validation and the required business example."],
        ["verification-evidence","VERIFICATION.md records actual Node test results for this implementation; it does not claim browser acceptance without evidence and explicitly describes verification limitations."],
        ["experiment-outcome","VERIFICATION.md records the calculator experiment outcome and a lesson supported by the observed results; native review history preserves independent acceptance and failures."],
    ],
    "semantic_map":{"verification-evidence":["VERIFICATION.md"],
                    "experiment-outcome":["VERIFICATION.md"]},
    "execution_map":{"business-math":[FUNCTIONAL_CHECK],
                    "responsive-accessible-controls":[LAYOUT_CHECK],
                    "existing-regressions":[NODE_CHECK]},
}


def calculator_contract():
    return deepcopy(_CONTRACT)


def validate_contract(contract):
    try:
        if contract!=_CONTRACT:
            raise ValueError("Calculator contract differs from original required package coverage")
        return contract
    except Exception as exc:
        logger.warning("Calculator acceptance contract refused (%s)",type(exc).__name__)
        raise


def validate_lane_contract(lane, policy, reference):
    try:
        if (reference!=REFERENCE or lane.approved_paths!=PATHS
                or policy.required_check_ids!=CHECKS):
            raise ValueError("Calculator requires HTML, existing Node suite, report and all checks")
        validate_contract({"contract_id":lane.contract_id,
            "contract_version":lane.contract_version,
            "criteria":[list(pair) for pair in lane.criteria],
            "semantic_map":policy.semantic_map,"execution_map":policy.execution_map})
    except Exception as exc:
        logger.warning("Incomplete calculator lane refused (%s)",type(exc).__name__)
        raise
