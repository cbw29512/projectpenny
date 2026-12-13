"""Strict LAN-safe aggregate; review receipts remain on the trusted host."""
import logging

from .command_metrics_transport import number

logger = logging.getLogger(__name__)
WORKERS = ("qc", "nucbox-qc")


def validate_review_metrics(row, now):
    """Validate coverage and exact counters; never infer authority from counts."""
    try:
        if row is None:
            return None
        fields = {"schema", "sampled_at", "scope", "tasks", "validated_policies",
                  "unavailable_policies", "candidate_attempts",
                  "verified_attempts", "unverified_attempts", "verdicts", "inspection_usage"}
        if type(row) is not dict or set(row) != fields:
            raise ValueError("Unexpected review metric fields")
        if (row["schema"] != "penny-product-review-metrics/v2"
                or row["scope"] != "protected-product-policy-records"):
            raise ValueError("Unexpected review metric identity")

        if not all(number(row[k]) for k in ("sampled_at", "tasks", "validated_policies",
                                           "unavailable_policies")):
            raise ValueError("Invalid policy coverage")
        if (not 1 <= row["tasks"] <= 20
                or row["validated_policies"]+row["unavailable_policies"] != row["tasks"]
                or row["sampled_at"] > now+2 or now-row["sampled_at"] > 45):
            raise ValueError("Stale or inconsistent policy coverage")
        if row["validated_policies"] == 0:
            if any(row[k] is not None for k in ("candidate_attempts", "verified_attempts",
                        "unverified_attempts", "verdicts", "inspection_usage")):
                raise ValueError("No validated policies; review coverage unknown")
            return dict(row)
        if not all(number(row[k]) for k in ("candidate_attempts", "verified_attempts",
                                            "unverified_attempts")):
            raise ValueError("Invalid review metric counts")
        if (row["candidate_attempts"] > 100
                or row["verified_attempts"]+row["unverified_attempts"] != row["candidate_attempts"]):
            raise ValueError("Inconsistent review coverage")
        if not row["verified_attempts"]:
            if row["verdicts"] is not None or row["inspection_usage"] is not None:
                raise ValueError("No verified reviews")
            return dict(row)
        counts = row["verdicts"]
        if (type(counts) is not dict or set(counts) != {"pass", "fail", "blocked"}
                or not all(number(v) for v in counts.values())
                or sum(counts.values()) != row["verified_attempts"]):
            raise ValueError("Inconsistent verified verdicts")
        usage = row["inspection_usage"]
        if type(usage) is not dict or set(usage) != set(WORKERS):
            raise ValueError("Unexpected inspection workers")
        for worker in WORKERS:
            values = usage[worker]
            if (type(values) is not dict
                    or set(values) != {"observations", "input_tokens", "output_tokens"}
                    or not all(number(v) for v in values.values())
                    or not number(values["input_tokens"]+values["output_tokens"])
                    or (values["observations"] == 0
                        and (values["input_tokens"] or values["output_tokens"]))):
                raise ValueError("Invalid inspection counters")
        return dict(row)
    except Exception as exc:
        logger.warning("Review metrics rejected (%s)", type(exc).__name__)
        return None
