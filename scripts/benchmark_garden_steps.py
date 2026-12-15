"""Compare one lower-step garden illustration against its retained production baseline.

Default is read-only. Explicit plan digest and existing resource admission gate
are required for inference. Never replace production artwork or approve quality.
"""
import argparse
from copy import deepcopy
import json
import logging
import os
from pathlib import Path

from scripts.compare_print_reference import compare, inspect, digest
from scripts.plan_garden_continuity import build, fingerprint
from scripts.render_garden_scene import completed, render
from scripts.print_story_contract import read_record
from scripts.trial_print_reference import write

logger = logging.getLogger(__name__)
CANDIDATES = (20,16,12,8)


def design(plan, baseline, steps):
    try:
        if type(steps) is not int or steps not in CANDIDATES:
            raise ValueError("Require bounded lower-step candidate")
        scene = next(s for s in plan["scenes"] if s["asset"] == "plant-line")
        if scene["steps"] != 28 or scene["method"] != "anchor_only":
            raise ValueError("Require qualified 28-step planting baseline")
        evidence = completed(baseline,plan,scene)
        revised = deepcopy(plan)
        new_scene = next(s for s in revised["scenes"] if s["asset"] == "plant-line")
        new_scene["steps"] = steps
        return {"schema":"penny.garden-step-experiment/v1",
                "baseline_plan_sha256":fingerprint(plan),
                "baseline_result_sha256":digest(Path(baseline)/"result.json"),
                "baseline_candidate_sha256":evidence["candidate_sha256"],
                "baseline_seconds":evidence["elapsed_seconds"],
                "steps":steps,"candidate_plan":revised,
                "owner_approved":False,"publication_authorized":False}
    except Exception:
        logger.exception("Step experiment planning refused")
        raise


def command_signature(trial, root):
    # Normalize only known per-run paths and the variable being measured.
    command = list(trial["command"])
    if command[command.index("--steps")+1] != str(trial["steps"]):
        raise ValueError("Recorded step count differs from invocation")
    command[command.index("--steps")+1] = "<steps>"
    for flag,filename in (("--image-paths","anchor.png"),("--output","candidate.png")):
        i = command.index(flag)+1
        if command[i] != str(Path(root)/filename):
            raise ValueError("Unexpected reference/output path")
        command[i] = "<"+filename+">"
    return command


def reconcile(baseline, candidate):
    try:
        a,_ = inspect(baseline)
        b,_ = inspect(candidate)
        if command_signature(a,baseline) != command_signature(b,candidate):
            raise ValueError("FLUX commands differ beyond inference steps")
        return compare(baseline,candidate)
    except Exception:
        logger.exception("Controlled FLUX comparison refused")
        raise


def execute(plan, experiment, expected, baseline, water, artwork, model, output,
            *, renderer=render):
    try:
        if fingerprint(experiment) != expected or design(plan,baseline,experiment["steps"]) != experiment:
            raise ValueError("Exact experiment plan required")
        root = Path(output)
        if not root.is_absolute() or root.parent.resolve(strict=True) != root.parent:
            raise ValueError("Require canonical existing output parent")
        revised = experiment["candidate_plan"]
        scene = next(s for s in revised["scenes"] if s["asset"] == "plant-line")
        if root.is_symlink():
            raise ValueError("Unsafe experiment directory")
        if root.exists():
            if not (root/"result.json").is_file():
                raise ValueError("Partial experiment retained; no duplicate generation")
        else:
            renderer(revised,scene,water,artwork,model,root)
        completed(root,revised,scene)
        report = reconcile(baseline,root)
        if design(plan,baseline,experiment["steps"]) != experiment:
            raise ValueError("Baseline evidence changed")
        report.update(experiment_sha256=expected,production_settings_changed=False)
        target = root/"comparison.json"
        if not target.exists():
            write(target,report)
        if target.is_symlink() or read_record(target)[0] != report:
            raise ValueError("Existing comparison differs")
        return report
    except Exception:
        logger.exception("Step experiment stopped; retain all evidence")
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("jobs","artwork","water","continuity","model","output"):
        parser.add_argument(key)
    parser.add_argument("--steps",type=int,choices=CANDIDATES,default=16)
    parser.add_argument("--apply-plan-sha256")
    args = parser.parse_args()
    os.umask(0o077)
    logging.basicConfig(level=logging.INFO)
    try:
        plan = build(args.jobs,args.artwork,args.water)
        continuity = Path(args.continuity)
        if read_record(continuity/"plan.json")[0] != plan:
            raise ValueError("Retained continuity plan differs")
        baseline = continuity/"plant-line"
        experiment = design(plan,baseline,args.steps)
        expected = args.apply_plan_sha256
        result = execute(plan,experiment,expected,baseline,args.water,args.artwork,args.model,args.output) if expected else {
            "plan":experiment,"plan_sha256":fingerprint(experiment)}
        print(json.dumps(result,indent=2))
    except Exception:
        logger.exception("FLUX step experiment failed")
        raise


if __name__ == "__main__":
    main()
