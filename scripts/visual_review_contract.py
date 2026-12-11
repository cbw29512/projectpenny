"""Validate per-shot visual review; derive a bounded private repair decision.

This is a candidate evidence contract, not an authenticated Hermes receipt.
No native completion, approval or publication is granted here.
"""
from hashlib import sha256
import logging
from pathlib import Path

if __package__:
    from .cinematic_shot_graph import load_plan
    from .selected_shot_artwork import selected
    from .opening_edit_contract import read_json
    from .video_project_direction import targets, bounded_text
else:
    from cinematic_shot_graph import load_plan
    from selected_shot_artwork import selected
    from opening_edit_contract import read_json
    from video_project_direction import targets, bounded_text

logger = logging.getLogger(__name__)
CRITERIA = ("identity", "wardrobe", "environment", "props_action",
            "composition", "anatomy", "style", "unwanted_text")
MAX_REPAIRS = 4


def decide(plan_path, artwork, review_path):
    """Verify image bytes and require a complete structured observation set."""
    try:
        plan = load_plan(plan_path)
        plan_hash = sha256(Path(plan_path).read_bytes()).hexdigest()
        root = Path(artwork)
        report_path = root / "report.json"
        report = read_json(report_path)
        review = read_json(review_path)
        shot = review["shot"]
        attempt = review["attempt"]
        if (review["schema"] != "penny.visual-review/v1"
                or review["plan_sha256"] != plan_hash
                or review["direction_sha256"] != plan["direction_sha256"]
                or review["artwork_report_sha256"] != sha256(report_path.read_bytes()).hexdigest()
                or shot not in {row["id"] for row in plan["shots"]}
                or type(attempt) is not int or not 0 <= attempt <= MAX_REPAIRS
                or attempt != report.get("repair_attempt", 0)):
            raise ValueError("Review scope or attempt mismatch")
        bounded_text(review["reviewer"], "reviewer")
        candidates = [row for row in report["candidates"] if row["shot"] == shot]
        observations = review["candidates"]
        expected = [row["sha256"] for row in candidates]
        if (not 1 <= len(expected) <= 2 or len(set(expected)) != len(expected)
                or [row["sha256"] for row in observations] != expected):
            raise ValueError("Review must cover every exact candidate in report order")
        accepted, failed, blocked = [], [], []
        for row in observations:
            digest = row["sha256"]
            selected(plan_path, root, shot, digest)
            checks = row["criteria"]
            if set(checks) != set(CRITERIA):
                raise ValueError("Incomplete visual criteria")
            for criterion, finding in checks.items():
                if (set(finding) != {"status", "observation"}
                        or finding["status"] not in ("pass", "fail", "blocked")):
                    raise ValueError(f"Invalid observation for {criterion}")
                bounded_text(finding["observation"], "visual observation")
            statuses = {finding["status"] for finding in checks.values()}
            correction = bounded_text(row["correction"], "correction", empty=True)
            if "blocked" in statuses:
                blocked.append(digest)
            elif "fail" in statuses:
                if not correction.strip():
                    raise ValueError("Rejected candidate requires a concrete correction")
                failed.append((digest, correction))
            else:
                if correction:
                    raise ValueError("Passing candidate cannot request repair")
                accepted.append(digest)
        decision = {"schema": "penny.visual-decision/v1", "shot": shot,
                    "plan_sha256": plan_hash, "direction_sha256": plan["direction_sha256"],
                    "review_sha256": sha256(Path(review_path).read_bytes()).hexdigest(),
                    "artwork_report_sha256": review["artwork_report_sha256"],
                    "attempt": attempt, "native_accepted": False,
                    "publication_authorized": False, "review_authenticated": False}
        if accepted:
            return {**decision, "action": "retain_candidate", "sha256": accepted[0]}
        if blocked or attempt >= MAX_REPAIRS:
            return {**decision, "action": "hold", "reason": "blocked_review_or_retry_limit"}
        # Do not silently apply a repair path that lacks a character reference.
        if shot not in targets(plan):
            return {**decision, "action": "hold", "reason": "original_regeneration_required"}
        if not failed:
            raise ValueError("No actionable review finding")
        rejected, correction = failed[0]
        return {**decision, "action": "refine_character",
                "rejected_sha256": rejected, "correction": correction,
                "next_attempt": attempt + 1}
    except Exception:
        logger.exception("Visual review refused")
        raise
