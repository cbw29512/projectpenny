"""Universal contract coverage; candidate capabilities are explicit."""
from dataclasses import replace
from types import SimpleNamespace
import unittest
from penny.qc.adapter_config import AdapterConfig
from penny.qc.p01_review_worker import P01ReviewPolicy
from penny.qc.product_coverage import validate_product_coverage
from test_qc_p01_review_worker import fixtures


class ProductCoverageTests(unittest.TestCase):
    def test_non_scripture_contract_coverage(self):
        for artifact, check in (("adventure.md","rules-check"),
                                ("story.md","continuity-check"),
                                ("episode.mp4","media-decode")):
            with self.subTest(artifact=artifact):
                lane = SimpleNamespace(criteria=(("objective","Qualified check"),
                    ("creative","Review narrative description")),
                    approved_paths=frozenset({artifact,"synopsis.md"}))
                policy = P01ReviewPolicy(frozenset({check}),{"creative":["synopsis.md"]},
                    {"objective":[check]},AdapterConfig("synthetic","c"*64,8192,
                        True,20000,2048,20000,30),"independent-test")
                limits = fixtures.intake_fixtures.LIMITS
                self.assertEqual(validate_product_coverage(policy,lane,limits=limits,
                    supported_checks=frozenset({check})),dict(lane.criteria))
                with self.assertRaisesRegex(ValueError,"not implemented"):
                    validate_product_coverage(policy,lane,limits=limits,
                        supported_checks=frozenset())
                with self.assertRaises(ValueError):
                    validate_product_coverage(replace(policy,semantic_map={}),lane,
                        limits=limits,supported_checks=frozenset({check}))
