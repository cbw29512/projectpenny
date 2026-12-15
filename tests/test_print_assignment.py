"""Offline brief planning and complete assignment wiring tests."""
from contextlib import nullcontext
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from scripts.plan_print_assignment import example, generate_plan, MODEL
from scripts.print_brief_contract import check_plan, validate_brief
from scripts.run_print_assignment import run, inspect_assignment
from scripts.visual_story_compile import compile_project


def fixture():
    project = example("coloring_book")
    layout = project["outputs"]["coloring_book"]
    brief = {"schema": "penny.print-brief/v1", "id": project["id"], "title": project["title"],
             "audience": project["audience"], "objective": "Create an original lighthouse story.",
             "kind": "coloring_book", "pages": len(layout["pages"]), "panels_per_page": 1,
             **{k: layout[k] for k in ("style", "trim_width_mils", "trim_height_mils", "margin_mils")}}
    return brief, project


class PrintAssignmentTests(TestCase):
    def test_owner_brief_scope(self):
        brief, project = fixture()
        self.assertEqual(check_plan(project, brief), project)
        for key, value in (("pages", 7), ("panels_per_page", 2), ("margin_mils", True)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate_brief({**brief, key: value})
        for key in ("title", "audience", "id"):
            altered = {**project, key: "other"}
            with self.assertRaises(ValueError):
                check_plan(altered, brief)

    def test_no_unrequested_output_or_unused_assets(self):
        brief, project = fixture()
        altered = deepcopy(project)
        altered["assets"].append({**altered["assets"][0], "id": "extra"})
        with self.assertRaises(ValueError):
            check_plan(altered, brief)

    def test_real_compiler_and_history_prompt_with_one_repair(self):
        brief, project = fixture()
        history = [{"reported_owner_feedback": {"note": "Use open coloring areas."}}]
        sent = []
        def transport(route, payload=None, **kwargs):
            self.assertEqual(route, "/api/chat")
            sent.append(payload)
            answer = {**project, "title": "wrong"} if len(sent) == 1 else project
            return {"model": MODEL, "done": True, "done_reason": "stop",
                    "prompt_eval_count": 200, "eval_count": 300,
                    "message": {"role": "assistant", "content": json.dumps(answer)}}
        with TemporaryDirectory() as temp, \
                patch("scripts.plan_print_assignment.worker_slot", return_value=nullcontext()), \
                patch("scripts.plan_print_assignment.require_idle"), \
                patch("scripts.plan_print_assignment.model_preflight"), \
                patch("scripts.plan_print_assignment.memory_sample",
                      return_value={"free_percent": 80, "swap_used_bytes": 0}):
            root = Path(temp) / "plan"
            result = generate_plan(brief, history, root, model_digest="a"*64, transport=transport)
            self.assertTrue(result["compiled"])
            self.assertEqual(result["attempt"], 2)
            self.assertTrue((root / "jobs/coloring_book.json").is_file())
            self.assertEqual(json.loads(sent[0]["messages"][1]["content"])["historical_outcomes"], history)
            self.assertIn("failed validation", sent[1]["messages"][1]["content"])
            self.assertEqual(result["historical_outcomes_used"], 1)

    def test_assignment_uses_same_history_for_both_stages(self):
        brief, project = fixture()
        history = [{"reported_owner_feedback": {"note": "Keep line art clean."}}]
        def plan(brief_arg, history_arg, output, **kwargs):
            self.assertEqual(history_arg, history)
            output.mkdir()
            (output / "project.json").write_text(json.dumps(project))
            manifest = compile_project(output / "project.json", output / "jobs")
            return {"compiled": True, "jobs": manifest["jobs"]}
        with TemporaryDirectory() as temp, \
                patch("scripts.run_print_assignment.require_checkpoint"), \
                patch("scripts.run_print_assignment.preflight", return_value={"pillow": "v1"}), \
                patch("scripts.run_print_assignment.discover", return_value=(["prior"], history)), \
                patch("scripts.run_print_assignment.generate_plan", side_effect=plan), \
                patch("scripts.run_print_assignment.produce", return_value={
                    "state": "awaiting_owner", "pdf": "draft/export/interior.pdf",
                    "pdf_sha256": "pdf"}) as produce:
            result = run(brief, Path(temp).resolve(), "sdxl", model_digest="a"*64)
            self.assertEqual(result["state"], "awaiting_owner")
            self.assertEqual(produce.call_args.kwargs["expected_history"], history)
            self.assertEqual(produce.call_args.kwargs["learn_from"], ["prior"])
            self.assertEqual(result["pdf"], "production/draft/export/interior.pdf")

    def test_failed_planning_never_renders(self):
        brief, _ = fixture()
        with TemporaryDirectory() as temp, \
                patch("scripts.run_print_assignment.require_checkpoint"), \
                patch("scripts.run_print_assignment.preflight", return_value={}), \
                patch("scripts.run_print_assignment.discover", return_value=([], [])), \
                patch("scripts.run_print_assignment.generate_plan", return_value={"compiled": False}), \
                patch("scripts.run_print_assignment.produce") as produce:
            result = run(brief, Path(temp).resolve(), "sdxl", model_digest="a"*64)
            self.assertEqual(result["state"], "blocked")
            produce.assert_not_called()

    def test_missing_checkpoint_never_starts_planning(self):
        brief, _ = fixture()
        with TemporaryDirectory() as temp, \
                patch("scripts.run_print_assignment.preflight", return_value={}), \
                patch("scripts.run_print_assignment.require_checkpoint", side_effect=ValueError("missing")), \
                patch("scripts.run_print_assignment.generate_plan") as plan:
            with self.assertRaises(ValueError):
                run(brief, Path(temp).resolve(), "absent", model_digest="a"*64)
            plan.assert_not_called()
            self.assertFalse((Path(temp) / brief["id"]).exists())

    def test_preflight_is_read_only(self):
        brief, _ = fixture()
        with TemporaryDirectory() as temp, \
                patch("scripts.run_print_assignment.preflight", return_value={"pillow": "v1"}), \
                patch("scripts.run_print_assignment.require_checkpoint"), \
                patch("scripts.run_print_assignment.discover", return_value=([], [])), \
                patch("scripts.run_print_assignment.generate_plan") as plan:
            root, versions, profile, prior, history = inspect_assignment(
                brief, Path(temp).resolve(), "sdxl", model_digest="a"*64)
            self.assertFalse(root.exists())
            self.assertEqual(versions, {"pillow": "v1"})
            self.assertEqual(prior, [])
            self.assertEqual(history, [])
            plan.assert_not_called()
