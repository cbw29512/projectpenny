"""Penny worker interface for failure evidence and preventive lessons."""
import argparse
import json
import logging
from pathlib import Path

from penny_originals.learning_store import list_records, record_failure, record_lesson


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--queue-root", required=True, type=Path)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list")
    failure = commands.add_parser("failure")
    failure.add_argument("--job-id", required=True)
    failure.add_argument("--evidence", required=True)
    lesson = commands.add_parser("lesson")
    lesson.add_argument("--failure-id", required=True)
    lesson.add_argument("--root-cause", required=True)
    lesson.add_argument("--preventive-check", required=True)
    lesson.add_argument("--verification", required=True)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    try:
        if args.command == "list":
            output = list_records(args.queue_root)
        elif args.command == "failure":
            output = record_failure(args.queue_root, args.job_id, "production_failure", args.evidence)
        else:
            output = record_lesson(args.queue_root, args.failure_id, args.root_cause,
                                   args.preventive_check, args.verification)
        print(json.dumps(output, ensure_ascii=False, indent=2))
    except (OSError, ValueError, TypeError, KeyError):
        logging.exception("Penny learning operation failed")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
