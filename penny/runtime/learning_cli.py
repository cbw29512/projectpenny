"""Trusted local business learning commands; no public or automatic authority."""
import argparse
import json
import logging
from uuid import UUID

from penny.business.experiment_learning import request_lesson
from penny.business.learning_worklist import learning_worklist
from penny.business.learning_planner import plan_next_lesson
from penny.business.followup import plan_followup
from penny.business.measurement_compare import compare_measurements
from penny.memory.review import approve
from .config import load_config
from .private_evidence import read_evidence,read_private_file

logger=logging.getLogger(__name__)


def parser():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--config",required=True)
    commands=p.add_subparsers(dest="action",required=True)
    commands.add_parser("list")
    next_cmd=commands.add_parser("next")
    next_cmd.add_argument("--reviewer-id",required=True,type=UUID)
    next_cmd.add_argument("--confirm",action="store_true")
    for name,identity in (("learn","event_id"),("followup","root_id"),
                          ("approve-lesson","task_id")):
        cmd=commands.add_parser(name)
        cmd.add_argument(identity,type=UUID)
        cmd.add_argument("--reviewer-id",required=True,type=UUID)
        cmd.add_argument("--confirm",action="store_true")
        if name=="approve-lesson":
            cmd.add_argument("--review-ref",required=True)
            cmd.add_argument("--evidence-file",required=True)
            cmd.add_argument("--content-file",required=True)
            cmd.add_argument("--retention-seconds",required=True,type=int)
    compare=commands.add_parser("compare")
    compare.add_argument("before_id",type=UUID)
    compare.add_argument("after_id",type=UUID)
    return p


def main(argv=None):
    logging.basicConfig(level=logging.INFO)
    a=parser().parse_args(argv)
    try:
        if a.action in ("learn","followup","approve-lesson","next") and not a.confirm:
            logger.warning("Explicit local confirmation required")
            return 1
        dsn=load_config(a.config,"operator").dsn
        if a.action=="list":
            result=learning_worklist(dsn)
        elif a.action=="next":
            receipt=plan_next_lesson(dsn,reviewer_id=a.reviewer_id,confirmed=True)
            print(json.dumps({"status":receipt.status,"task_id":str(receipt.task_id)
                if receipt.task_id else None,"replayed":receipt.replayed}))
            return 0 if receipt.status in ("accept","busy","hour_already_requested",
                "no_eligible_work","learning_quota") else 1
        elif a.action=="compare":
            result=compare_measurements(dsn,a.before_id,a.after_id)
        elif a.action=="approve-lesson":
            # Exact reviewed text, not stripped or changed on the operator's behalf.
            content=read_private_file(a.content_file,4000).decode("utf-8")
            ok=approve(dsn,a.task_id,reviewer_id=a.reviewer_id,
                review_ref=a.review_ref,evidence=read_evidence(a.evidence_file),
                expected_content=content,retention_seconds=a.retention_seconds)
            print(json.dumps({"approved":ok}))
            return 0 if ok else 1
        else:
            fn,identity=(request_lesson,a.event_id) if a.action=="learn" else (plan_followup,a.root_id)
            receipt=fn(dsn,identity,reviewer_id=a.reviewer_id,confirmed=True)
            print(json.dumps({"status":receipt.status,"task_id":str(receipt.task_id)
                if receipt.task_id else None,"replayed":receipt.replayed}))
            return 0 if receipt.status=="accept" else 1
        if result is None:
            raise PermissionError("local learning operation unavailable")
        print(json.dumps(result,default=str,ensure_ascii=True,indent=2))
        return 0
    except Exception as exc:
        logger.error("Local learning command failed (%s)",type(exc).__name__)
        return 1


if __name__=="__main__":
    raise SystemExit(main())
