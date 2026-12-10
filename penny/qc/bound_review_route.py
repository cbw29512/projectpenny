"""Select a native QC executor only after the caller authenticates its claim."""
import logging

from .p01_review_worker import P01ReviewPolicy
from .text_review_worker import TextReviewPolicy
from .web_review_worker import WebReviewPolicy
from .browser_commissioning import BrowserCommissioning, commissioned_runner

logger = logging.getLogger(__name__)


def select_review_route(conn, context, policy, *, claim, text_executor,
                        scripture_executor, web_executor, read_reference, open_runner):
    """Return a typed executor and fixed options; no fallback or state mutation."""
    try:
        # Explicit dispatch prevents unknown policy types falling into scripture QC.
        options = {}
        kind = type(policy.review_policy)
        if kind is TextReviewPolicy:
            execute = text_executor
        elif kind is P01ReviewPolicy:
            execute = scripture_executor
        elif kind is WebReviewPolicy:
            execute = web_executor
            # Only the protected deployment policy may supply this link.
            # The policy loader must independently gate commissioning.
            link = getattr(policy, "browser_link", None)
            commissioning = getattr(policy, "browser_commissioning", None)
            if (link is None or type(commissioning) is not BrowserCommissioning
                    or commissioning.task_id != context["task_id"]
                    or commissioning.credential_sha256 != link.credential_sha256):
                raise ValueError("Protected browser route not commissioned")
            roots = (policy.db, policy.submission.workspace,
                     policy.submission.archive_root, policy.log_root,
                     policy.receipt_root, policy.good_root)
            # Resolve the protected credential only after authenticating QC.
            claim(conn, context, policy, phase="review", profile=policy.review.reviewer_profile)
            cfg = read_reference(link, protected_paths=roots)
            options["trusted_runner"] = commissioned_runner(commissioning, cfg,
                open_runner(cfg, protected_paths=roots,
                            runtime_revision=commissioning.runtime_revision))
            claim(conn, context, policy, phase="review", profile=policy.review.reviewer_profile)
        else:
            raise ValueError("Unsupported bound review policy type")
        return execute, options
    except Exception as exc:
        logger.warning("Native review route selection refused (%s)", type(exc).__name__)
        raise
