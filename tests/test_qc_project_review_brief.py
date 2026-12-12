"""Protected project context travels through the existing review request."""
from dataclasses import replace
import json
from types import SimpleNamespace
import unittest

from penny.qc.common import canonical_sha256
from penny.qc.project_review_brief import contextualize_criteria, SCHEMA
from penny.qc.native_manifest import build_request
from penny.qc.hermes_submission import validate_submission_request
from penny.qc.inspection import inspect_submission
from test_qc_hermes_submission import NativeSubmissionTests
from test_qc_inspection import InspectionTests
from test_qc_request import LIMITS


class ProjectBriefTests(unittest.TestCase):
    def setUp(self):
        self.brief = {"schema":SCHEMA,"task_id":"task-1","contract_id":"python-module",
            "contract_version":"2","product":"Printable adventure",
            "domain":"D&D 2014","audience":"New players",
            "intended_use":"One session at level 3","applicable_standard":"Approved 2014 rules"}
        self.criteria = (("structure","Required sections"),("clarity","Explain the player objective"))

    def compile(self, **changes):
        args = dict(task_id="task-1",contract_id="python-module",contract_version="2",
                    criteria=self.criteria,semantic_ids=frozenset({"clarity"}),limits=LIMITS)
        args.update(changes)
        return contextualize_criteria(self.brief,**args)

    def test_context_is_bound_without_changing_execution_requirement(self):
        compiled = dict(self.compile())
        self.assertEqual(compiled["structure"],self.criteria[0][1])
        self.assertIn("D&D 2014",compiled["clarity"])
        self.assertIn("not evidence",compiled["clarity"])
        self.assertTrue(compiled["clarity"].endswith(self.criteria[1][1]))
        self.brief["audience"]="Experienced players"
        self.assertNotEqual(compiled,dict(self.compile()))

    def test_missing_foreign_unbounded_and_duplicate_input_refused(self):
        for overrides in ({"task_id":"foreign"},{"contract_version":"3"},
                          {"semantic_ids":frozenset({"missing"})},
                          {"criteria":self.criteria+self.criteria},
                          {"limits":replace(LIMITS,max_text_chars=40)}):
            with self.subTest(overrides=overrides), self.assertRaises(ValueError):
                self.compile(**overrides)
        self.brief["applicable_standard"]=""
        with self.assertRaises(ValueError):
            self.compile()

    def test_brief_not_supplied_by_producer_and_archived_request_is_fenced(self):
        fixture=NativeSubmissionTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        lane=replace(fixture.lane,contract_version="2",criteria=self.compile())
        request=build_request("task-1",1,lane=lane,
            artifact_kinds={"src/main.py":"document"},limits=LIMITS,now=1000)
        self.assertEqual(request["acceptance_criteria"][1]["text"],dict(lane.criteria)["clarity"])
        validate_submission_request(request,lane=lane,producer_run_id=1,limits=LIMITS,now=1000)
        self.brief["audience"]="Different audience"
        changed=replace(lane,criteria=self.compile())
        with self.assertRaisesRegex(ValueError,"criteria differ"):
            validate_submission_request(request,lane=changed,producer_run_id=1,limits=LIMITS,now=1000)

    def test_actual_semantic_adapter_receives_context_and_exact_requirement(self):
        fixture=InspectionTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        requirement=fixture.request["acceptance_criteria"][0]["text"]
        criteria=self.compile(criteria=(("tests",requirement),),semantic_ids=frozenset({"tests"}))
        fixture.request["acceptance_criteria"][0]["text"]=dict(criteria)["tests"]
        fixture.request["submission"]["contract_version"]="2"
        result=inspect_submission(fixture.request,{fixture.path:fixture.raw},
            criterion_id="tests",artifact_path=fixture.path,approved_criteria=dict(criteria),
            expected_contract_id="python-module",expected_contract_version="2",
            adapter=fixture.adapter,limits=LIMITS,now=1000,
            required_artifacts_by_criterion={"tests":[fixture.path]})
        sent=next(payload for path,payload in fixture.calls if path=="/api/chat")
        self.assertEqual(json.loads(sent["messages"][1]["content"])["criterion"],dict(criteria)["tests"])
        self.assertEqual(result["request_sha256"],canonical_sha256(fixture.request))
