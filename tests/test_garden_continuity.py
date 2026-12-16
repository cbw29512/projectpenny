"""Exercise continuity planning/resume without running inference."""
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from penny.qc.macbook_admission import MacBookSlotBusy
from scripts.compare_print_reference import inspect
from scripts.plan_garden_continuity import ASSETS, plan_from
from scripts.render_garden_scene import scene_identity
from scripts.run_garden_continuity import execute
from scripts.trial_print_reference import command_for
from test_compare_print_reference import fixture


def inputs(root):
    water = root/"water"
    fixture(water, 28, 1400)
    path = water/"trial.json"
    trial = json.loads(path.read_bytes())
    trial["reference_mode"] = "anchor_only"
    path.write_text(json.dumps(trial))
    path = water/"result.json"
    result = json.loads(path.read_bytes())
    result["trial_sha256"] = sha256((water/"trial.json").read_bytes()).hexdigest()
    path.write_text(json.dumps(result))
    trial, result = inspect(water)
    job = {"project": "garden-robots-pilot",
           "assets": [{"id": key, "characters": ["bot"], "prompt": key} for key in ASSETS]}
    evidence = {"job_sha256": trial["job_sha256"], "report_sha256": trial["source_report_sha256"],
                "candidates": [{"file": key+"-1.png", "sha256": trial["composition_sha256"]}
                               for key in ASSETS]}
    return water, job, evidence, trial, result


def fake_render(plan, scene, water, artwork, model, root):
    fixture(root, scene["steps"], 600)
    path = root/"trial.json"
    trial = json.loads(path.read_bytes())
    trial.update(scene_identity(plan, scene))
    trial["command"] = command_for("cli", "model", root, scene["prompt"],
                                  steps=scene["steps"], seed=scene["seed"], anchor_only=True)
    path.write_text(json.dumps(trial))
    path = root/"result.json"
    result = json.loads(path.read_bytes())
    result["asset"] = scene["asset"]
    candidate = scene["asset"].encode()
    (root/"candidate.png").write_bytes(candidate)
    result["candidate_sha256"] = sha256(candidate).hexdigest()
    result["trial_sha256"] = sha256((root/"trial.json").read_bytes()).hexdigest()
    path.write_text(json.dumps(result))


class ContinuityTests(TestCase):
    def test_order_and_scope(self):
        with TemporaryDirectory() as temp:
            water, job, evidence, trial, result = inputs(Path(temp).resolve())
            plan = plan_from(job, trial["job_sha256"], evidence, trial, result)
            self.assertEqual([x["asset"] for x in plan["scenes"]], list(ASSETS))
            self.assertEqual([x["method"] for x in plan["scenes"]],
                             ["anchor_only", "reuse_trial", "anchor_only"])
            self.assertFalse(plan["owner_approved"])
            job["assets"][0]["characters"] = ["other"]
            with self.assertRaises(ValueError):
                plan_from(job, trial["job_sha256"], evidence, trial, result)

    def test_deferred_resume_and_idempotence(self):
        with TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            water, job, evidence, trial, result = inputs(root)
            plan = plan_from(job, trial["job_sha256"], evidence, trial, result)
            calls = []
            def render(*args):
                scene = args[1]
                calls.append(scene["asset"])
                if scene["asset"] == "bloom-line":
                    raise MacBookSlotBusy("occupied")
                fake_render(*args)
            output = root/"batch"
            row = execute(plan, water, root, "model", output, renderer=render)
            self.assertEqual(row["state"], "deferred")
            self.assertEqual(row["next_asset"], "bloom-line")
            self.assertEqual(calls, ["plant-line", "bloom-line"])
            calls.clear()
            def resume(*args):
                calls.append(args[1]["asset"])
                fake_render(*args)
            row = execute(plan, water, root, "model", output, renderer=resume)
            self.assertEqual(calls, ["bloom-line"])
            self.assertEqual(row["state"], "awaiting_owner")
            self.assertFalse(row["visual_continuity_verified"])
            calls.clear()
            self.assertEqual(execute(plan, water, root, "model", output, renderer=resume), row)
            self.assertEqual(calls, [])
            (output/"plant-line"/"candidate.png").write_bytes(b"tampered")
            with self.assertRaises(ValueError):
                execute(plan, water, root, "model", output, renderer=resume)

    def test_partial_and_changed_plan_refused(self):
        with TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            water, job, evidence, trial, result = inputs(root)
            plan = plan_from(job, trial["job_sha256"], evidence, trial, result)
            output = root/"batch"
            def partial(*args):
                args[-1].mkdir()
                raise RuntimeError("render failure")
            with self.assertRaises(RuntimeError):
                execute(plan, water, root, "model", output, renderer=partial)
            with self.assertRaises(ValueError):
                execute(plan, water, root, "model", output, renderer=fake_render)
            plan["scenes"][0]["prompt"] = "changed"
            with self.assertRaises(ValueError):
                execute(plan, water, root, "model", output, renderer=fake_render)
