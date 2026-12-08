"""Exercise authorized predecessor lookup and role isolation."""
from types import SimpleNamespace as Row
from dataclasses import asdict
import unittest
from unittest.mock import patch

from penny.runtime.bound_learning import parse_learning_scope, prior_lessons
from penny.runtime.native_decision_history import DecisionLane


class BoundLearningTests(unittest.TestCase):
    def setUp(self):
        self.lane=DecisionLane("penny-business","/db","next","/work","next-proposal",
                               "authority","penny-research","qc",2)
        self.prior=DecisionLane("penny-business","/db","prior","/old","old-proposal",
                                "authority","penny-research","qc",2)
        self.scope=parse_learning_scope({"predecessors":[asdict(self.prior)],
                                         "topics":["market"],"limit":2},self.lane)
        self.policy=Row(learning_scope=self.scope,archive_root="/archive")

    def test_foreign_scope_refused(self):
        row=asdict(self.prior)
        row["authority_ref"]="foreign"
        with self.assertRaises(ValueError):
            parse_learning_scope({"predecessors":[row],"topics":["market"],"limit":2},self.lane)

    def test_qc_never_reads_commercial_decisions(self):
        with patch("penny.runtime.bound_learning.kernel") as kernel:
            self.assertEqual(prior_lessons(None,self.policy,"qc",now=100),[])
            kernel.assert_not_called()

    def test_native_receipt_required_for_next_assignment(self):
        with patch("penny.runtime.bound_learning.validate_lane"), \
             patch("penny.runtime.bound_learning.validate_archive_root"), \
             patch("penny.runtime.bound_learning.kernel") as kernel, \
             patch("penny.runtime.bound_learning.reconcile_native_decision") as reconcile, \
             patch("penny.runtime.bound_learning.decision_context") as project:
            kernel.return_value.list_events.return_value=[Row(kind="completed",run_id=3)]
            kernel.return_value.list_runs.return_value=[Row(id=3,profile="penny",ended_at=90)]
            reconcile.return_value={"status":"reconciled","receipt":"exact-receipt"}
            project.return_value=()
            self.assertEqual(prior_lessons(None,self.policy,"research",now=100),[])
            self.assertEqual(project.call_args.args[1],["exact-receipt"])
            self.assertEqual(project.call_args.kwargs["allowed_topics"],frozenset({"market"}))
            reconcile.return_value={"status":"pending"}
            with self.assertRaises(ValueError):
                prior_lessons(None,self.policy,"research",now=100)
