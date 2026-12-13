"""Independent oracle for the existing digital product profit contract.

This computes expected values, not the candidate's implementation. A trusted
runner must capture actual application results and bind them to an immutable
revision before this can contribute native review evidence.
"""
from dataclasses import dataclass
from fractions import Fraction
import logging

from .exact_numeric import compare_numbers, exact_decimal

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ProfitInputs:
    selling_price: str
    units_sold: int
    orders: int
    platform_percent: str
    fixed_fee_per_order: str
    additional_expenses: str


def expected_profit(inputs):
    """Return exact values; avoid premature rounding of currency or margin."""
    try:
        if type(inputs) is not ProfitInputs:
            raise ValueError("Explicit profit input schema required")
        units, orders = inputs.units_sold, inputs.orders
        if (type(units) is not int or type(orders) is not int
                or not 0 <= orders <= units <= 10**12):
            raise ValueError("Invalid order or unit count")
        price, percent, fixed, expenses = (
            exact_decimal(value) for value in (
                inputs.selling_price, inputs.platform_percent,
                inputs.fixed_fee_per_order, inputs.additional_expenses))
        # Initial nonnegative-input interpretation; the versioned contract
        # must explicitly approve bounds and presentation/rounding policy.
        if min(price, fixed, expenses) < 0 or not 0 <= percent <= 100:
            raise ValueError("Invalid price, fee or expense")
        gross = price * units
        percentage_fees = gross * percent / 100
        fixed_fees = fixed * orders
        fees = percentage_fees + fixed_fees
        net = gross - fees - expenses
        return {
            "gross_revenue": gross,
            "percentage_fees": percentage_fees,
            "fixed_fees": fixed_fees,
            "total_fees": fees,
            "net_profit": net,
            "margin_percent": net / gross * 100 if gross else None,
        }
    except Exception as exc:
        logger.warning("Profit oracle input refused (%s)", type(exc).__name__)
        raise


def inspect_profit(inputs, observed, *, tolerances):
    """Compare complete captured results against independently computed values.

    This pure comparison is not a trusted execution receipt or proof that a
    candidate was actually run. Never use producer-supplied observations alone.
    """
    try:
        findings = compare_numbers(expected_profit(inputs), observed, tolerances)
        return {
            "schema": "penny.profit-oracle-report/v1",
            "status": "failed" if findings else "passed",
            "findings": list(findings),
            "execution_verified": False,
            "production_authorized": False,
        }
    except Exception as exc:
        logger.warning("Profit comparison refused (%s)", type(exc).__name__)
        raise
