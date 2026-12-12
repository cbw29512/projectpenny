"""Actual structural text checks with protected explicit specifications."""
from types import SimpleNamespace
import unittest

from penny.qc.text_structure_check import inspect_text, parse_text_specs, CHECK_ID
from penny.qc.text_review_worker import TextReviewPolicy, validate_text_policy
from penny.qc.adapter_config import AdapterConfig
from penny.qc.p01_edition import LIVE_P01_TASK
from test_qc_request import LIMITS


class TextStructureTests(unittest.TestCase):
    def setUp(self):
        self.lane=SimpleNamespace(approved_paths=frozenset({"story.md"}),
            criteria=(("structure","Required sections"),("plot","Coherent plot")))
        self.raw=[{"path":"story.md","min_words":3,"max_words":20,"required_lines":["# Story"]}]
        self.policy=TextReviewPolicy(frozenset({CHECK_ID}),{"plot":["story.md"]},
            {"structure":[CHECK_ID]},AdapterConfig("synthetic","c"*64,8192,True,
            20000,2048,20000,30),"independent-test")

    def specs(self):
        return parse_text_specs(self.raw,self.lane,limits=LIMITS)

    def test_reusable_check_and_seeded_defects(self):
        specs=self.specs()
        self.assertEqual(inspect_text(specs,{"story.md":b"# Story\nA tale."})["status"],"passed")
        for raw,code in ((b"short","word-count-out-of-range"),
                         (b"An adequate tale.","missing-required-line"),
                         (b"\xff","invalid-utf8"),
                         (b"# Story\nA tale.\x00","invalid-control-character")):
            with self.subTest(code=code):
                report=inspect_text(specs,{"story.md":raw})
                self.assertEqual(report["status"],"failed")
                self.assertIn(code,[f["code"] for f in report["findings"]])
                self.assertFalse(report["production_authorized"])

    def test_no_unapproved_artifact_or_invalid_range(self):
        for change in ({"path":"../secret"},{"max_words":1},{"required_lines":["# Story"]*2}):
            with self.subTest(change=change):
                original=self.raw
                self.raw=[dict(original[0],**change)]
                with self.assertRaises(ValueError):
                    self.specs()
                self.raw=original

    def test_no_p01_bypass_or_structure_only_creative_policy(self):
        from dataclasses import replace
        validate_text_policy(self.policy,self.lane,self.raw,task_id="synthetic-story",limits=LIMITS)
        with self.assertRaises(ValueError):
            validate_text_policy(self.policy,self.lane,self.raw,task_id=LIVE_P01_TASK,limits=LIMITS)
        with self.assertRaises(ValueError):
            validate_text_policy(replace(self.policy,semantic_map={}),self.lane,self.raw,
                                 task_id="synthetic-story",limits=LIMITS)
