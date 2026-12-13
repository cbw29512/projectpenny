"""Exact numeric comparison primitives for independent QC.

Inputs and observations are bounded decimal strings; binary floats and
model-authored formulas are deliberately not accepted.
"""
from fractions import Fraction
import logging
import re

logger = logging.getLogger(__name__)
_DECIMAL = re.compile(r"-?(?:0|[1-9][0-9]{0,17})(?:\.[0-9]{1,12})?")


def exact_decimal(value):
    """Parse a finite base-10 value without binary rounding or implicit coercion."""
    try:
        if type(value) is not str or _DECIMAL.fullmatch(value) is None:
            raise ValueError("Expected bounded decimal string")
        return Fraction(value)
    except Exception as exc:
        logger.warning("Exact numeric input refused (%s)", type(exc).__name__)
        raise


def compare_numbers(expected, observed, tolerances):
    """Compare trusted exact expectations to independently captured values.

    None means explicitly not applicable. Tolerances are protected contract
    inputs, not selected by the producer or inferred from the discrepancy.
    Malformed observations are not silently coerced into valid numbers.
    """
    try:
        if (any(type(row) is not dict for row in (expected, observed, tolerances))
                or not 1 <= len(expected) <= 64
                or set(expected) != set(observed)
                or set(expected) != set(tolerances)):
            raise ValueError("Numeric result fields differ from approved contract")
        findings = []
        for key, target in expected.items():
            if type(key) is not str or not key or len(key) > 80:
                raise ValueError("Invalid numeric field identity")
            if target is not None and type(target) is not Fraction:
                raise ValueError("Expected value must be an exact fraction")
            tolerance = exact_decimal(tolerances[key])
            if tolerance < 0:
                raise ValueError("Negative comparison tolerance")
            actual = observed[key]
            if target is None:
                if tolerance:
                    raise ValueError("Not-applicable result cannot have a tolerance")
                if actual is not None:
                    findings.append({"field": key, "code": "expected-not-applicable"})
                continue
            if actual is None:
                findings.append({"field": key, "code": "missing-numeric-result"})
                continue
            try:
                value = exact_decimal(actual)
            except ValueError:
                findings.append({"field": key, "code": "invalid-numeric-result"})
                continue
            if abs(value - target) > tolerance:
                findings.append({"field": key, "code": "numeric-mismatch"})
        return tuple(findings)
    except Exception as exc:
        logger.warning("Independent numeric comparison refused (%s)", type(exc).__name__)
        raise
