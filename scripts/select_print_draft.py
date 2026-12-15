"""Convert Penny's explicit draft choices into an exact existing print selection.

No AI QC, approval, inference, publishing or implicit candidate choice.
"""
import argparse
import json
import logging
from pathlib import Path

from scripts.verify_print_candidates import verify
from scripts.print_story_contract import read_record

logger = logging.getLogger(__name__)


def build_selection(evidence, choices):
    """Validate exact candidate identity and preserve compiler asset order."""
    try:
        if evidence.get("integrity_pass") is not True:
            raise ValueError("Candidate integrity is not established")
        if set(choices) != {"schema", "job_sha256", "report_sha256", "choices"}:
            raise ValueError("Unexpected draft choice fields")
        if (choices["schema"] != "penny.print-draft-choices/v1"
                or choices["job_sha256"] != evidence["job_sha256"]
                or choices["report_sha256"] != evidence["report_sha256"]):
            raise ValueError("Draft choices belong to different candidate bytes")
        candidates = {}
        for row in evidence["candidates"]:
            candidates.setdefault(row["asset"], {})[row["sha256"]] = row
        selected = choices["choices"]
        if not isinstance(selected, list) or len(selected) != len(candidates):
            raise ValueError("One explicit choice per asset is required")
        by_asset = {}
        for row in selected:
            if not isinstance(row, dict) or set(row) != {"asset", "sha256"}:
                raise ValueError("Invalid draft choice")
            asset, digest = row["asset"], row["sha256"]
            if asset in by_asset or digest not in candidates.get(asset, {}):
                raise ValueError("Duplicate or unknown draft candidate")
            by_asset[asset] = digest
        return {"schema": "penny.story-print-selection/v1",
                "job_sha256": evidence["job_sha256"],
                "report_sha256": evidence["report_sha256"],
                "assets": [{"asset": asset, "sha256": by_asset[asset]}
                           for asset in candidates]}
    except Exception:
        logger.exception("Draft selection refused")
        raise


def select(jobs, kind, artwork, choices_path, output):
    """Reverify actual image bytes before writing a new draft selection."""
    try:
        evidence = verify(jobs, kind, artwork)
        choices, _ = read_record(choices_path)
        result = build_selection(evidence, choices)
        # Exclusive creation preserves previous choices and avoids silent overwrite.
        with Path(output).open("x", encoding="utf-8") as target:
            json.dump(result, target, indent=2)
        return result
    except Exception:
        logger.exception("Cannot create draft print selection")
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("jobs", "kind", "artwork", "choices_path", "output"):
        parser.add_argument(name)
    logging.basicConfig(level=logging.INFO)
    print(json.dumps(select(**vars(parser.parse_args())), indent=2))
