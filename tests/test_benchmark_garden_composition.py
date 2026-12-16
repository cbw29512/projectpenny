"""The next composition candidate changes only the planting prompt."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from scripts.benchmark_garden_composition import design, execute
from scripts.plan_garden_continuity import plan_from, fingerprint
from test_garden_continuity import inputs, fake_render


class CompositionBenchmarkTests(TestCase):
    def test_prompt_only_and_checkpoint_reuse(self):
        with TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            water,job,evidence,trial,result = inputs(root)
            plan = plan_from(job,trial["job_sha256"],evidence,trial,result)
            baseline = root/"baseline"
            fake_render(plan,plan["scenes"][0],water,root,"model",baseline)
            experiment = design(plan,baseline)
            revised = experiment["candidate_plan"]
            self.assertNotEqual(revised["scenes"][0]["prompt"],plan["scenes"][0]["prompt"])
            self.assertEqual({k:v for k,v in revised["scenes"][0].items() if k!="prompt"},
                             {k:v for k,v in plan["scenes"][0].items() if k!="prompt"})
            self.assertEqual(revised["scenes"][1:],plan["scenes"][1:])
            self.assertIn("single large oval seed",revised["scenes"][0]["prompt"])
            calls = []
            def renderer(*args):
                calls.append(args[1]["asset"])
                fake_render(*args)
            dest = root/"candidate"
            sha = fingerprint(experiment)
            with self.assertRaises(ValueError):
                execute(plan,experiment,"0"*64,baseline,water,root,"model",dest,renderer=renderer)
            self.assertEqual(calls,[])
            row = execute(plan,experiment,sha,baseline,water,root,"model",dest,renderer=renderer)
            self.assertFalse(row["quality_verified"])
            self.assertEqual(row["state"],"awaiting_owner")
            self.assertEqual(execute(plan,experiment,sha,baseline,water,root,"model",dest,renderer=renderer),row)
            self.assertEqual(calls,["plant-line"])
