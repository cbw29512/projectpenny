"""Test controlled lower-step trial against retained 28-step artwork, without inference."""
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from scripts.benchmark_garden_steps import design, execute, reconcile
from scripts.plan_garden_continuity import plan_from, fingerprint
from test_garden_continuity import inputs, fake_render


class StepBenchmarkTests(TestCase):
    def test_only_steps_change_and_completed_candidate_is_reused(self):
        with TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            water, job, evidence, trial, result = inputs(root)
            plan = plan_from(job,trial["job_sha256"],evidence,trial,result)
            baseline = root/"baseline"
            fake_render(plan,plan["scenes"][0],water,root,"model",baseline)
            experiment = design(plan,baseline,16)
            self.assertEqual(plan["scenes"][0]["steps"],28)
            self.assertEqual(experiment["candidate_plan"]["scenes"][0]["steps"],16)
            self.assertEqual(experiment["candidate_plan"]["scenes"][1:],plan["scenes"][1:])
            calls = []
            def renderer(*args):
                calls.append(args[1]["steps"])
                fake_render(*args)
                path = args[-1]/"result.json"
                row = json.loads(path.read_text())
                row["elapsed_seconds"] = 300
                path.write_text(json.dumps(row))
            dest = root/"candidate"
            expected = fingerprint(experiment)
            with self.assertRaises(ValueError):
                execute(plan,experiment,"0"*64,baseline,water,root,"model",dest,renderer=renderer)
            self.assertEqual(calls,[])
            report = execute(plan,experiment,expected,baseline,water,root,"model",dest,renderer=renderer)
            self.assertEqual(report["speed_ratio"],2.0)
            self.assertFalse(report["production_settings_changed"])
            self.assertEqual(report["quality"],"awaiting_owner")
            self.assertEqual(execute(plan,experiment,expected,baseline,water,root,"model",dest,renderer=renderer),report)
            self.assertEqual(calls,[16])
            # A command with a changed model or any other setting is not a
            # controlled step comparison, even with internally consistent hashes.
            path = dest/"trial.json"
            row = json.loads(path.read_text())
            row["command"][row["command"].index("--model")+1] = "other"
            raw = json.dumps(row).encode()
            path.write_bytes(raw)
            result_path = dest/"result.json"
            row = json.loads(result_path.read_text())
            row["trial_sha256"] = sha256(raw).hexdigest()
            result_path.write_text(json.dumps(row))
            with self.assertRaises(ValueError):
                reconcile(baseline,dest)

    def test_no_partial_overwrite_or_invalid_step_budget(self):
        with TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            water, job, evidence, trial, result = inputs(root)
            plan = plan_from(job,trial["job_sha256"],evidence,trial,result)
            baseline = root/"baseline"
            fake_render(plan,plan["scenes"][0],water,root,"model",baseline)
            with self.assertRaises(ValueError):
                design(plan,baseline,28)
            experiment = design(plan,baseline,12)
            dest = root/"candidate"
            dest.mkdir()
            def renderer(*args):
                self.fail("Partial directory must not be overwritten")
            with self.assertRaises(ValueError):
                execute(plan,experiment,fingerprint(experiment),baseline,water,root,"model",dest,renderer=renderer)
