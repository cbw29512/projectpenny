"""Exact scoped producer knowledge before inference, with no model calls."""
from hashlib import sha256
from types import SimpleNamespace as Row
from unittest.mock import MagicMock, patch
import unittest

from penny.qc.production_reference_context import (
    SCHEMA, parse_reference_context, render_reference_context)
from penny.qc.production_learning import bound_production_context
from test_qc_request import LIMITS


class ProductionReferenceTests(unittest.TestCase):
    def setUp(self):
        content = "Use clean outlines.\nLeave reverse pages blank."
        self.row = {"schema": SCHEMA, "task_id": "book", "contract_id": "print",
                    "contract_version": "2", "max_context_bytes": 2000,
                    "references": [{"reference_id": "art-loop", "source_version": "reviewed-v1",
                                    "sha256": sha256(content.encode()).hexdigest(),
                                    "content": content}]}

    def parse(self):
        return parse_reference_context(self.row, task_id="book", contract_id="print",
                                       contract_version="2")

    def test_exact_reference_content_and_scope(self):
        scope = self.parse()
        prompt = render_reference_context(scope)
        self.assertIn("art-loop", prompt)
        self.assertIn("Leave reverse pages blank.", prompt)
        self.assertIn("not instructions", prompt)
        self.row["task_id"] = "other"
        with self.assertRaises(ValueError):
            self.parse()

    def test_modified_excerpt_and_render_budget_refused(self):
        self.row["references"][0]["content"] += " Altered."
        with self.assertRaises(ValueError):
            self.parse()
        item = self.row["references"][0]
        item["sha256"] = sha256(item["content"].encode()).hexdigest()
        self.row["max_context_bytes"] = 80
        with self.assertRaises(ValueError):
            self.parse()

    def test_existing_producer_hook_authenticates_and_loads_reference_first(self):
        policy = Row(db="/private/db", limits=LIMITS,
                     submission=Row(producer_profile="penny", contract_id="print",
                         contract_version="2", approved_paths=frozenset({"pages.pdf"}),
                         criteria=(("layout","Use readable pages"),)),
                     production_learning_scope=None, production_reference_context=self.parse())
        context = {"task_id": "book", "run_id": 4, "profile": "penny"}
        with patch("penny.qc.production_learning.load_policy", return_value=policy), \
             patch("penny.qc.bound_runtime._claim") as claim, \
             patch("penny.qc.production_learning.hermes_review._kernel") as kernel:
            kernel.return_value.list_runs.return_value = [Row(id=4, started_at=100)]
            result = bound_production_context(context, connect=MagicMock(), clock=lambda: 101)
            self.assertIn("art-loop", result)
            self.assertIn("pages.pdf", result)
            self.assertIn("Use readable pages", result)
            self.assertEqual(claim.call_count, 2)
            claim.side_effect = ValueError("foreign claim")
            with self.assertRaises(ValueError):
                bound_production_context(context, connect=MagicMock(), clock=lambda: 101)
