"""Execute the existing P01 checker against native-selected archived bytes.

The trusted runtime supplies independently approved private reference inputs.
This is one deterministic check, not the full P01 verdict or authorization.
"""
from dataclasses import dataclass
from hashlib import sha256
import logging
from pathlib import Path
from time import time

from . import hermes_review
from .common import canonical_bytes, canonical_sha256, digest
from .hermes_review_intake import load_native_review
from .p01_scripture_check import MAX_BYTES, inspect_chapter
from .p01_edition import EDITION_CHECK_ID, reconcile_answer_key
from .private_record import persist_private_record
from .p01_web_baseline import inspect_baseline, MANIFEST
from .p01_reviewed_tests import CHECK_ID as REVIEWED_TEST_ID, inspect_reviewed_tests

BASELINE_CHECK_ID = "p01-web-baseline-v1"

logger = logging.getLogger(__name__)
CHECK_ID = "p01-scripture-exact"
CANDIDATE = "scripture/genesis-01.json"
SOURCE = "scripture/source/GEN01.htm"


@dataclass(frozen=True)
class P01Reference:
    # These values are provisioned by the trusted runner, not by Penny.
    source: bytes
    source_sha256: str
    comparison: bytes
    comparison_sha256: str
    owner_key: bytes | None = None
    owner_key_sha256: str | None = None


def run_native_p01_check(conn, task_id, *, submission_lane, review_lane,
                         reviewer_run_id, reference, approved_check_ids,
                         limits, log_root, check_id=CHECK_ID):
    """Run one actual independent check and persist its exact log.

    No model inference, arbitrary producer code execution, mutable source reads
    or scheduler transitions. Only exact reviewed scripts may execute. Caller must authenticate the runner, authorize
    reference digests, select the P01 contract and pin the board connection.
    """
    try:
        if (type(reference) is not P01Reference
                or type(approved_check_ids) is not frozenset
                or check_id not in (CHECK_ID, EDITION_CHECK_ID, BASELINE_CHECK_ID, REVIEWED_TEST_ID)
                or check_id not in approved_check_ids):
            raise ValueError("Missing approved P01 check/reference")
        if check_id in (BASELINE_CHECK_ID, REVIEWED_TEST_ID):
            from .p01_web_contract import is_web_baseline, PATHS
            from .p01_edition import LIVE_P01_TASK
            if (task_id != LIVE_P01_TASK or not is_web_baseline(submission_lane)
                    or submission_lane.approved_paths != PATHS):
                raise ValueError("Prospective WEB check outside approved native lane")
        for raw, expected in ((reference.source, reference.source_sha256),
                              (reference.comparison, reference.comparison_sha256)):
            digest(expected, "approved P01 input digest")
            if (type(raw) is not bytes or not 0 < len(raw) <= MAX_BYTES
                    or sha256(raw).hexdigest() != expected):
                raise ValueError("Actual approved P01 input bytes differ")
        root = Path(log_root).resolve(strict=True)
        for path in (submission_lane.workspace, submission_lane.archive_root):
            other = Path(path).resolve(strict=True)
            if root.is_relative_to(other) or other.is_relative_to(root):
                raise ValueError("P01 evidence storage must be disjoint")
        now = int(time())
        request, artifacts = load_native_review(conn, task_id,
            submission_lane=submission_lane, review_lane=review_lane,
            reviewer_run_id=reviewer_run_id, limits=limits, now=now)
        kb = hermes_review._kernel()
        snapshot, started = hermes_review._snapshot(kb, conn, request,
                                                      review_lane, reviewer_run_id)
        if now < started:
            raise ValueError("Invalid native reviewer clock")
        if CANDIDATE not in artifacts or len(artifacts[CANDIDATE]) > MAX_BYTES:
            raise ValueError("Missing or oversized P01 candidate")
        # Source evidence is independently pinned. When the source snapshot
        # is also in the submission, require exact identity with that input.
        if SOURCE in artifacts and artifacts[SOURCE] != reference.source:
            raise ValueError("Archived P01 source differs from approved source")
        if check_id == EDITION_CHECK_ID:
            report = reconcile_answer_key(reference.owner_key,
                key_sha256=reference.owner_key_sha256, comparison=reference.comparison,
                comparison_sha256=reference.comparison_sha256)
        elif check_id == BASELINE_CHECK_ID:
            report = inspect_baseline(artifacts[CANDIDATE], artifacts[MANIFEST],
                reference.source, reference.comparison, source_sha256=reference.source_sha256,
                comparison_sha256=reference.comparison_sha256)
        elif check_id == REVIEWED_TEST_ID:
            report = inspect_reviewed_tests(artifacts)
        else:
            report = inspect_chapter(artifacts[CANDIDATE], reference.comparison,
                reference_sha256=reference.comparison_sha256, source_sha256=reference.source_sha256)
        finished = int(time())
        if finished < now:
            raise ValueError("P01 execution clock moved backward")
        identity = {"review_id": request["review_id"], "task_id": task_id,
            "revision": request["submission"]["revision"],
            "manifest_sha256": request["submission"]["manifest_sha256"],
            "check_id": check_id}
        log = {"schema": "penny.p01-execution-log/v1", **identity,
               "request_sha256": canonical_sha256(request),
               "reviewer_run_id": reviewer_run_id, "finished_at": finished,
               "report": report}
        raw = canonical_bytes(log)
        if len(raw) > limits.max_payload_bytes:
            raise ValueError("P01 execution log exceeds configured limit")
        log_hash = sha256(raw).hexdigest()
        persist_private_record(log_root, log_hash, raw)
        if hermes_review._snapshot(kb, conn, request, review_lane, reviewer_run_id)[0] != snapshot:
            raise ValueError("Native review changed during P01 execution")
        record = {**identity, "status": report["status"],
                  "log_sha256": log_hash, "finished_at": finished}
        return record, report
    except Exception as exc:
        logger.warning("Native P01 execution stopped (%s)", type(exc).__name__)
        raise
