"""Read-only local product lesson, reconstructed from exact recorded outcomes."""
import argparse
import json
import logging
from uuid import UUID

from penny.business.sticker_lesson import report
from .config import load_config

logger = logging.getLogger(__name__)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config",required=True)
    parser.add_argument("--parent",required=True,type=UUID)
    parser.add_argument("--experiment",required=True,type=UUID)
    parser.add_argument("--reviewer-id",required=True,type=UUID)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO)
    try:
        dsn = load_config(args.config,"operator").dsn
        lesson = report(dsn,args.parent,args.experiment,reviewer_id=args.reviewer_id)
        if lesson is None:
            print(json.dumps({"status":"evidence_unavailable"}))
            return 1
        print(json.dumps(lesson,indent=2,sort_keys=True))
        return 0
    except Exception as exc:
        logger.error("Lesson report refused (%s)",type(exc).__name__)
        return 1


if __name__=="__main__":
    raise SystemExit(main())
