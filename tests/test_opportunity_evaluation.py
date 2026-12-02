"""Advisory evaluation never promotes or predicts commercial success."""
import unittest
from penny.business.opportunity_evaluation import Criterion, Finding, Observation, evaluate

DIGEST = "a"*64


class OpportunityEvaluationTests(unittest.TestCase):
    def test_no_evidence_means_research(self):
        result=evaluate(())
        self.assertEqual(len(result["research_gaps"]),len(Criterion))
        self.assertEqual(result["next_step"],"collect_evidence")
        self.assertFalse(result["experiment_authorized"])

    def test_contradiction_prioritized_over_gaps(self):
        result=evaluate((Observation(Criterion.COST,Finding.CONTRADICTED,DIGEST),))
        self.assertEqual(result["contradictions"],["production_cost"])
        self.assertEqual(result["next_step"],"resolve_contradictions")

    def test_complete_findings_still_require_review(self):
        result=evaluate(tuple(Observation(c,Finding.SUPPORTED,DIGEST) for c in Criterion))
        self.assertEqual(result["next_step"],"independent_review")
        self.assertFalse(result["evidence_verified"])
        self.assertFalse(result["commercial_release_authorized"])

    def test_reject_missing_digest_and_duplicate(self):
        with self.assertRaises(ValueError):
            evaluate((Observation(Criterion.DEMAND,Finding.SUPPORTED),))
        obs=Observation(Criterion.DEMAND,Finding.UNKNOWN)
        with self.assertRaises(ValueError):
            evaluate((obs,obs))
