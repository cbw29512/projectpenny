"""Private showroom administration. No public delivery or sale authority."""
import argparse
import json
import logging
from uuid import UUID

from penny.business.preview import approve, read_preview, withdraw
from penny.business.sticker_quality import inspect_private
from penny.community.feedback_summary import feedback_summary
from .config import load_config
from .private_evidence import read_evidence, read_private_file

logger = logging.getLogger(__name__)


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--config", required=True)
    commands = p.add_subparsers(dest="action", required=True)
    for action in ("inspect", "summary", "withdraw"):
        cmd = commands.add_parser(action)
        cmd.add_argument("preview_id", type=UUID)
        if action == "withdraw":
            add_review_args(cmd)
    publish = commands.add_parser("approve-preview")
    publish.add_argument("task_id", type=UUID)
    publish.add_argument("--artifact-sha256", required=True)
    publish.add_argument("--title", required=True)
    publish.add_argument("--excerpt-file", required=True)
    publish.add_argument("--source-ref", required=True)
    publish.add_argument("--expires-at", type=int, required=True)
    add_review_args(publish)
    return p


def add_review_args(cmd):
    cmd.add_argument("--reviewer-id", type=UUID, required=True)
    cmd.add_argument("--evidence-ref", required=True)
    cmd.add_argument("--evidence-file", required=True)
    cmd.add_argument("--confirm", action="store_true")


def main(argv=None):
    logging.basicConfig(level=logging.INFO)
    a = parser().parse_args(argv)
    try:
        if a.action in ("approve-preview", "withdraw") and not a.confirm:
            raise PermissionError("explicit Maker confirmation required")
        dsn = load_config(a.config, "operator").dsn
        if a.action == "inspect":
            result = read_preview(dsn, a.preview_id)
        elif a.action == "summary":
            result = feedback_summary(dsn, a.preview_id)
        elif a.action == "withdraw":
            ok = withdraw(dsn, a.preview_id, reviewer_id=a.reviewer_id,
                          evidence_ref=a.evidence_ref,
                          evidence=read_evidence(a.evidence_file), confirmed=True)
            result = {"withdrawn": True} if ok else None
        else:
            # Only a verified sticker artifact is accepted by this entrypoint.
            # approve() repeats integrity/revocation checks under the write lock.
            source = inspect_private(dsn, a.task_id)
            if (not source or source["status"] != "private_prototype"
                    or source["quality_status"] == "revoked"
                    or source["artifact"]["content_sha256"] != a.artifact_sha256):
                raise PermissionError("sticker source unavailable")
            excerpt = read_private_file(a.excerpt_file, 8000).decode("utf-8")
            receipt = approve(
                dsn, a.task_id, source_ref=a.source_ref,
                artifact_sha256=a.artifact_sha256, title=a.title,
                preview_text=excerpt, reviewer_id=a.reviewer_id,
                evidence_ref=a.evidence_ref, evidence=read_evidence(a.evidence_file),
                expires_at=a.expires_at, confirmed=True)
            result = None if receipt is None else {
                "preview_id": str(receipt.entry_id), "replayed": receipt.replayed,
                "public_delivery_authorized": False,
                "commercial_release_authorized": False}
        if result is None:
            raise PermissionError("showroom operation refused")
        print(json.dumps(result, ensure_ascii=True, sort_keys=True, indent=2))
        return 0
    except Exception as exc:
        logger.error("Showroom operation refused (%s)", type(exc).__name__)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
