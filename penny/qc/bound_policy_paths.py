"""Canonical storage and role boundaries shared by native policy families."""
import logging
from pathlib import Path

logger = logging.getLogger(__name__)


def validate_lane_paths(row, lane, review, root, *, remote_schema):
    """Validate role identity, storage separation and existing native paths."""
    try:
        if (lane.board != row["board"] or review.board != lane.board
                or lane.producer_profile != "penny" or lane.reviewer_profile != review.reviewer_profile
                or review.reviewer_profile != "qc"
                or review.worker_id != ("nucbox-qc" if remote_schema else "qc")
                or review.good_workspace is not None or type(review.correction_limit) is not int
                or review.correction_limit < 0
                or set(row["artifact_kinds"]) != lane.approved_paths):
            raise ValueError("Unapproved native deployment lane")
        paths = [row["db"], lane.workspace, lane.archive_root, row["log_root"],
                 row["receipt_root"], row["good_root"], str(root)]
        for path in paths:
            p = Path(path)
            if not p.is_absolute() or p.resolve(strict=True) != p:
                raise ValueError("Noncanonical native deployment path")
        # No policy, DB or private evidence root may overlap the producer.
        resolved = [Path(p) for p in paths]
        for i, a in enumerate(resolved):
            for b in resolved[i+1:]:
                if a.is_relative_to(b) or b.is_relative_to(a):
                    raise ValueError("Native policy/storage roots overlap")
        if not Path(row["db"]).is_file() or not Path(lane.workspace).is_dir():
            raise ValueError("Missing native DB or workspace")
        return paths
    except Exception as exc:
        logger.warning("Native lane/storage validation refused (%s)", type(exc).__name__)
        raise
