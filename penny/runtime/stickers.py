"""Local Maker-only sticker workflow; no network or commercial release."""
import argparse
import json
import logging
import sys
from uuid import UUID
from penny.business.sticker_workshop import submit_stickers,render_private
from penny.business.sticker_quality import inspect_private,review,export_private
from penny.business.sticker_review_state import CRITERIA
from .config import load_config
from .private_evidence import read_evidence


def parser():
    p=argparse.ArgumentParser(description="Private Penny Sticker Workshop")
    p.add_argument("--config",required=True)
    commands=p.add_subparsers(dest="action",required=True)
    submit=commands.add_parser("submit")
    submit.add_argument("opportunity_id",type=UUID)
    submit.add_argument("--key",required=True)
    submit.add_argument("--reviewer-id",required=True,type=UUID)
    submit.add_argument("--confirm",action="store_true")
    for name in ("render","inspect","preview","review","revoke","export"):
        cmd=commands.add_parser(name)
        cmd.add_argument("task_id",type=UUID)
        if name in ("render","review","revoke"):
            cmd.add_argument("--confirm",action="store_true")
        if name in ("review","revoke","export"):
            cmd.add_argument("--digest",required=True)
        if name in ("review","revoke"):
            cmd.add_argument("--reviewer-id",required=True,type=UUID)
            cmd.add_argument("--source-ref",required=True)
            cmd.add_argument("--evidence-ref",required=True)
            cmd.add_argument("--evidence-file",required=True)
        if name=="review":
            for k in CRITERIA:
                cmd.add_argument("--"+k,required=True,choices=("pass","fail"))
        if name=="export":
            cmd.add_argument("--review-id",required=True,type=UUID)
    return p


def write_svg(data):
    if sys.stdout.isatty():
        raise ValueError("redirect SVG to a protected local file with umask 077")
    sys.stdout.buffer.write(data)
    sys.stdout.buffer.flush()


def main(argv=None):
    logging.basicConfig(level=logging.INFO)
    a=parser().parse_args(argv)
    try:
        dsn=load_config(a.config,"operator").dsn
        if a.action=="submit":
            receipt=submit_stickers(dsn,a.opportunity_id,key=a.key,
                reviewer_id=a.reviewer_id,confirmed=a.confirm)
            result={"status":receipt.status,"task_id":str(receipt.task_id) if receipt.task_id else None,
                    "replayed":receipt.replayed}
            print(json.dumps(result))
            return 0 if receipt.status=="accept" else 1
        if a.action=="render":
            result=render_private(dsn,a.task_id,confirmed=a.confirm)
        elif a.action in ("inspect","preview"):
            result=inspect_private(dsn,a.task_id)
            if a.action=="preview":
                if not result or result["status"]!="private_prototype":
                    raise PermissionError("preview unavailable")
                write_svg(result["artifact"]["content"].encode())
                return 0
        elif a.action in ("review","revoke"):
            if not a.confirm:
                raise ValueError("explicit confirmation required")
            revoked=a.action=="revoke"
            checks={k:False if revoked else getattr(a,k)=="pass" for k in CRITERIA}
            receipt=review(dsn,a.task_id,source_ref=a.source_ref,
                expected_content_sha256=a.digest,checks=checks,revoked=revoked,
                reviewer_id=a.reviewer_id,evidence_ref=a.evidence_ref,
                evidence=read_evidence(a.evidence_file),confirmed=True)
            result=None if receipt is None else {"review_id":str(receipt.entry_id),
                                                  "replayed":receipt.replayed}
        else:
            product=export_private(dsn,a.task_id,expected_review_id=a.review_id,
                                   expected_content_sha256=a.digest)
            if product is None:
                raise PermissionError("export refused")
            write_svg(product.content)
            return 0
        if result is None:
            raise PermissionError("sticker operation refused")
        # Keep SVG bytes out of terminal logs; preview is a separate action.
        result.pop("content",None)
        if result.get("artifact"):
            result["artifact"].pop("content",None)
        print(json.dumps(result,ensure_ascii=True,indent=2))
        return 0
    except Exception as exc:
        logging.error("Sticker command failed (%s)",type(exc).__name__)
        return 1


if __name__=="__main__":
    raise SystemExit(main())
