"""Production startup proof uses strict known-answer and fresh heartbeat."""
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from qualify_production_qc_http import check
from penny.qc.semantic_exam_cases import cases


class ProductionStartupTests(unittest.TestCase):
    def setUp(self):
        self.client = Mock()
        self.client.config.model = "synthetic"
        self.client.config.model_digest = "a"*64
        self.client.health.return_value = {"status": "ready", "last_success_at": 100,
                                           "checked_at": 100}
        case = cases()[0]
        self.client.inspect.return_value = {"observation": {
            "status": case.status, "line": case.line,
            "quote": case.artifact.splitlines()[case.line-1], "reason": "fixture"}}
        self.call = Mock(side_effect=[(401, {}), (400, {})])

    def verify(self):
        with patch("qualify_production_qc_http.time", return_value=100):
            return check(self.client, "x"*64, call=self.call)

    def test_known_answer(self):
        row = self.verify()
        self.assertTrue(row["actual_inspection"])
        self.assertFalse(row["product_accepted"])

    def test_unauthorized_acceptance(self):
        self.call.side_effect = [(200, {})]
        with self.assertRaises(ValueError):
            self.verify()
        self.client.inspect.assert_not_called()

    def test_wrong_observation(self):
        self.client.inspect.return_value["observation"]["status"] = "violated"
        with self.assertRaises(ValueError):
            self.verify()

    def test_stale_completion(self):
        self.client.health.return_value["last_success_at"] = 99
        with self.assertRaises(ValueError):
            self.verify()
