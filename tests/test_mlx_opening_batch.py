"""Retain existing accepted artwork and never repeat ambiguous work."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from scripts.run_mlx_opening import run,attempt


class OpeningBatchTests(TestCase):
    def test_existing_phone_and_anchor_never_render(self):
        batch={"model":"penny:latest","plan_sha256":"p","anchor_sha256":"a",
               "shots":[{"shot":"01","action":"retain_candidate"},
                        {"shot":"02","action":"refine_character"},
                        {"shot":"03","action":"refine_character"}]}
        saved={"shot":"02","action":"retain_candidate"}
        first={"shot":"03","action":"refine_character"}
        second={"shot":"03","action":"retain_candidate"}
        with TemporaryDirectory() as tmp, \
             patch("scripts.run_mlx_opening.compile_repairs",return_value=batch), \
             patch("scripts.run_mlx_opening.reconcile",return_value=saved), \
             patch("scripts.run_mlx_opening.attempt",side_effect=[first,second]) as work:
            opts={"retained_shot":"02","retained_first":"first","retained_second":"second"}
            preview=run("p","o","r","m",tmp,**opts)
            self.assertFalse(preview["all_candidates_selected"])
            work.assert_not_called()
            result=run("p","o","r","m",tmp,apply=True,**opts)
            self.assertTrue(result["all_candidates_selected"])
            self.assertFalse(result["native_accepted"])
            self.assertEqual([call.args[5] for call in work.call_args_list],["03","03"])
            self.assertEqual(work.call_args_list[1].kwargs["prior"],Path(tmp)/"03"/"attempt-1")

    def test_partial_render_never_resubmitted(self):
        with TemporaryDirectory() as tmp, \
             patch("scripts.run_mlx_opening.render") as render, \
             patch("scripts.run_mlx_opening.review") as review:
            (Path(tmp)/"result").mkdir()
            with self.assertRaises(ValueError):
                attempt("p","o","r",{},"m","03",tmp)
            render.assert_not_called()
            review.assert_not_called()

    def test_completed_review_reconciled_without_inference(self):
        with TemporaryDirectory() as tmp, \
             patch("scripts.run_mlx_opening.render") as render, \
             patch("scripts.run_mlx_opening.review") as review, \
             patch("scripts.run_mlx_opening.reconcile",return_value={"action":"retain_candidate"}) as bind:
            (Path(tmp)/"qc").mkdir()
            self.assertEqual(attempt("p","o","r",{},"m","03",tmp),{"action":"retain_candidate"})
            render.assert_not_called()
            review.assert_not_called()
            bind.assert_called_once()


    def test_temporary_memory_refusal_checkpoints_deferred(self):
        from scripts.mlx_resident_monitor import AdmissionDeferred
        batch={"model":"penny:latest","plan_sha256":"p","anchor_sha256":"a",
               "shots":[{"shot":"01","action":"retain_candidate"},
                        {"shot":"02","action":"refine_character"},
                        {"shot":"03","action":"refine_character"},
                        {"shot":"04","action":"refine_character"}]}
        with TemporaryDirectory() as tmp, \
             patch("scripts.run_mlx_opening.compile_repairs",return_value=batch), \
             patch("scripts.run_mlx_opening.reconcile",
                   return_value={"shot":"02","action":"retain_candidate"}), \
             patch("scripts.run_mlx_opening.attempt",
                   side_effect=AdmissionDeferred("fixture")) as work:
            result=run("p","o","r","m",tmp,retained_shot="02",
                       retained_first="first",retained_second="second",apply=True)
            self.assertTrue(result["deferred"])
            self.assertEqual(result["shots"][2]["state"],"deferred")
            self.assertEqual(result["shots"][3]["state"],"pending")
            self.assertFalse(result["all_candidates_selected"])
            work.assert_called_once()
            import json
            self.assertEqual(json.loads((Path(tmp)/"report.json").read_text()),result)
