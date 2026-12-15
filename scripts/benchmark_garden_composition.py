"""One isolated composition trial using the existing garden renderer.

Change the planting prompt only; retain the baseline model, seed and step budget.
Default is read-only, and no approved artwork is replaced.
"""
import argparse
from copy import deepcopy
import json
import logging
import os
from pathlib import Path

from scripts.benchmark_garden_steps import command_signature
from scripts.compare_print_reference import inspect, digest
from scripts.plan_garden_continuity import build, fingerprint, IDENTITY, STYLE
from scripts.print_story_contract import read_record
from scripts.render_garden_scene import completed, render
from scripts.trial_print_reference import write

logger = logging.getLogger(__name__)
# Replace ambiguous "glowing seed" and crowded background with one readable action.
ACTION = ("A single full-body robot stands beside a low garden bed. On the right "
          "side of the picture, its original round hand reaches down toward a "
          "single large oval seed sitting visibly in a small hole in the soil. "
          "The seed and hand are clearly separated from the torso. On the left "
          "side of the picture, its original watering-can arm remains at rest, "
          "with no water pouring. Both feet are visible. A simple soil mound and "
          "one short fence in the background. Keep the center uncluttered. "
          "No blooming flowers, extra arms, tools or floating objects.")


def design(plan, baseline):
    try:
        scene = next(s for s in plan["scenes"] if s["asset"] == "plant-line")
        if scene["steps"] != 28 or scene["method"] != "anchor_only":
            raise ValueError("Require original 28-step planting baseline")
        evidence = completed(baseline,plan,scene)
        revised = deepcopy(plan)
        next(s for s in revised["scenes"] if s["asset"] == "plant-line")["prompt"] = IDENTITY+ACTION+STYLE
        return {"schema":"penny.garden-composition-experiment/v1",
                "baseline_plan_sha256":fingerprint(plan),
                "baseline_result_sha256":digest(Path(baseline)/"result.json"),
                "baseline_candidate_sha256":evidence["candidate_sha256"],
                "candidate_plan":revised,"owner_approved":False,
                "publication_authorized":False}
    except Exception:
        logger.exception("Composition experiment planning refused")
        raise


def settings(trial, root):
    # The existing signature verifies the reference path and recorded steps.
    # Restore the actual steps; the prompt is the only variable in this trial.
    command = command_signature(trial,root)
    command[command.index("--steps")+1] = str(trial["steps"])
    command[command.index("--prompt")+1] = "<composition prompt>"
    return command


def execute(plan, experiment, expected, baseline, water, artwork, model, output,
            *, renderer=render):
    try:
        if fingerprint(experiment)!=expected or design(plan,baseline)!=experiment:
            raise ValueError("Require exact composition experiment")
        root = Path(output)
        if not root.is_absolute() or root.parent.resolve(strict=True)!=root.parent or root.is_symlink():
            raise ValueError("Require canonical private output directory")
        revised = experiment["candidate_plan"]
        scene = next(s for s in revised["scenes"] if s["asset"]=="plant-line")
        if root.exists():
            if not (root/"result.json").is_file():
                raise ValueError("Partial render retained; no overwrite")
        else:
            renderer(revised,scene,water,artwork,model,root)
        result = completed(root,revised,scene)
        a,_ = inspect(baseline)
        b,_ = inspect(root)
        if settings(a,baseline)!=settings(b,root) or design(plan,baseline)!=experiment:
            raise ValueError("Comparison inputs changed")
        report = {"schema":"penny.garden-composition-result/v1",
                  "experiment_sha256":expected,
                  "baseline_candidate_sha256":experiment["baseline_candidate_sha256"],
                  "candidate_sha256":result["candidate_sha256"],
                  "elapsed_seconds":result["elapsed_seconds"],
                  "preview_sha256":result["preview_sha256"],
                  "state":"awaiting_owner","quality_verified":False,
                  "owner_approved":False,"publication_authorized":False}
        target = root/"comparison.json"
        if not target.exists():
            write(target,report)
        if target.is_symlink() or read_record(target)[0]!=report:
            raise ValueError("Existing comparison differs")
        return report
    except Exception:
        logger.exception("Composition experiment stopped; retain evidence")
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("jobs","artwork","water","continuity","model","output"):
        parser.add_argument(key)
    parser.add_argument("--apply-plan-sha256")
    args = parser.parse_args()
    os.umask(0o077)
    logging.basicConfig(level=logging.INFO)
    try:
        plan = build(args.jobs,args.artwork,args.water)
        continuity = Path(args.continuity)
        if read_record(continuity/"plan.json")[0]!=plan:
            raise ValueError("Retained continuity plan differs")
        baseline = continuity/"plant-line"
        experiment = design(plan,baseline)
        expected = args.apply_plan_sha256
        result = execute(plan,experiment,expected,baseline,args.water,args.artwork,args.model,args.output) if expected else {
            "plan":experiment,"plan_sha256":fingerprint(experiment)}
        print(json.dumps(result,indent=2))
    except Exception:
        logger.exception("Composition experiment failed")
        raise


if __name__ == "__main__":
    main()
