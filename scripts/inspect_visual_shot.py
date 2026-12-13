"""Run an explicit private, local vision qualification for one shot."""
import argparse
from hashlib import sha256
import json
import logging
from pathlib import Path

from scripts.video_review_brief import reviewer
from scripts.visual_review_contract import decide
from scripts.local_visual_observer import observe, MODEL, CANDIDATE_MODELS

logger = logging.getLogger(__name__)


def inspect(plan, shot, artwork, originals, anchor, model_digest, output, *, observer=observe, model=MODEL, resident_context=None, fast=False):
    try:
        # The exact brief is generated locally, never supplied by the producer model.
        brief = reviewer(plan, shot, artwork, originals, anchor)
        context = brief["context"]
        root = Path(output)
        root.mkdir(mode=0o700, exist_ok=False)
        (root / "brief.json").write_text(json.dumps(brief, indent=2))
        rows = []
        for entry in brief["requests"]:
            options = {"model": model}
            if resident_context is not None:
                options["resident_context"] = resident_context
            if observer is observe or fast:
                def record(metric):
                    with (root / "timing.jsonl").open("a") as stream:
                        stream.write(json.dumps({"candidate_sha256":entry["candidate_sha256"],**metric})+"\n")
                options.update(fast=fast,record=record)
            result = observer(brief, entry, model_digest, **options)
            row = {"sha256": entry["candidate_sha256"], **result}
            # Preserve each completed observation if a later inference fails.
            # Partial records never constitute a complete review or decision.
            (root / f"observation-{len(rows)+1:02d}.json").write_text(
                json.dumps(row, indent=2))
            rows.append(row)
        # Refuse changes to the plan, references or candidate set during inspection.
        if reviewer(plan, shot, artwork, originals, anchor) != brief:
            raise ValueError("Visual review inputs changed")
        review = {"schema": "penny.visual-review/v1", "shot": shot,
                  "plan_sha256": context["plan_sha256"],
                  "direction_sha256": context["direction_sha256"],
                  "artwork_report_sha256": brief["artwork_report_sha256"],
                  "attempt": brief["attempt"], "reviewer": model,
                  "model_digest": model_digest, "resident_context": resident_context, "candidates": rows,
                  "review_authenticated": False, "publication_authorized": False}
        path = root / "review.json"
        path.write_text(json.dumps(review, indent=2))
        decision = decide(plan, artwork, path)
        (root / "decision.json").write_text(json.dumps(decision, indent=2))
        return decision
    except Exception:
        logger.exception("Private image inspection stopped")
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("plan", "shot", "artwork", "originals", "model_digest", "output"):
        parser.add_argument(name)
    parser.add_argument("--anchor-sha")
    parser.add_argument("--model", choices=sorted(CANDIDATE_MODELS), default=MODEL)
    parser.add_argument("--reuse-resident-context", type=int)
    parser.add_argument("--fast",action="store_true",help="Experimental resident Penny budget")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    print(json.dumps(inspect(args.plan, args.shot, args.artwork, args.originals,
                             args.anchor_sha, args.model_digest, args.output, model=args.model,
                             resident_context=args.reuse_resident_context,fast=args.fast), indent=2))
