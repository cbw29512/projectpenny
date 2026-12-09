"""Read-only bounded projections of authenticated historical product reviews.

Scope is explicitly approved task policies, not all company work. No receipt
recovery, task transition, raw artifact, reason, finding or credential export.
"""
import logging

from . import hermes_review
from .common import integer, text
from .review_recovery import reconcile_review

logger = logging.getLogger(__name__)
MAX_TASKS = 20
MAX_REVIEWS = 100


def project_review_history(conn, policies, *, now):
    """Count each review run once, including defects later corrected or blocked.

    The trusted caller must open the pinned native DB read-only and supply
    protected policies. Incomplete proof is reported separately from zero.
    """
    try:
        integer(now, "sample time")
        if type(policies) is not dict or not 1 <= len(policies) <= MAX_TASKS:
            raise ValueError("Explicit bounded product scope required")
        kb = hermes_review._kernel()
        candidates = []
        db_paths = set()
        for task_id, policy in policies.items():
            text(task_id, "task identity", 160)
            if policy.submission.board != "penny-business" or policy.review.board != "penny-business":
                raise ValueError("Foreign review scope")
            db_paths.add(policy.db)
            events = kb.list_events(conn, task_id)
            runs = kb.list_runs(conn, task_id)
            if len(events) > 2000 or len(runs) > 200:
                raise ValueError("History exceeds projection bound")
            # Only native review claims identify candidate review attempts;
            # an ordinary producer block or completion is not a QC verdict.
            claimed = {e.run_id for e in events if e.kind == "claimed"
                       and e.payload.get("source_status") == "review"}
            for run in runs:
                if run.id in claimed and run.ended_at is not None:
                    candidates.append((task_id, policy, run.id))
            if len(candidates) > MAX_REVIEWS:
                raise ValueError("Review scope exceeds projection bound")
        if len(db_paths) != 1:
            raise ValueError("Mixed native database scope")
        keys = {(task_id, run_id) for task_id, _, run_id in candidates}
        if len(keys) != len(candidates):
            raise ValueError("Duplicate native run")
        counts = {"pass": 0, "fail": 0, "blocked": 0}
        usage = {worker: {"observations": 0, "input_tokens": 0, "output_tokens": 0}
                 for worker in ("qc", "nucbox-qc")}
        verified = set()
        for task_id, policy, run_id in candidates:
            try:
                proof = reconcile_review(conn, task_id, submission_lane=policy.submission,
                    review_lane=policy.review, reviewer_run_id=run_id,
                    receipt_root=policy.receipt_root, good_root=policy.good_root,
                    limits=policy.limits, now=now, read_only=True)
                if proof["status"] != "reconciled" or proof["native_mutation"] is not False:
                    continue
                if proof["receipt_sha256"] in verified:
                    raise ValueError("Duplicate applied receipt")
                verified.add(proof["receipt_sha256"])
                counts[proof["verdict"]] += 1
                for name in usage[proof["worker"]]:
                    usage[proof["worker"]][name] += proof[name]
            except Exception as exc:
                logger.warning("Review metrics evidence unavailable (%s)", type(exc).__name__)
        return {"schema": "penny-product-review-metrics/v2", "sampled_at": now,
                "scope": "protected-product-policy-records", "tasks": len(policies),
                "validated_policies": len(policies), "unavailable_policies": 0,
                "candidate_attempts": len(candidates), "verified_attempts": len(verified),
                "unverified_attempts": len(candidates)-len(verified),
                "verdicts": counts if verified else None,
                "inspection_usage": usage if verified else None}
    except Exception as exc:
        logger.warning("Product review history unavailable (%s)", type(exc).__name__)
        return None
