import unittest

from penny.runtime.production_transport import validate_production


class ProductionTransportTests(unittest.TestCase):
    def setUp(self):
        self.row = dict(board="fixture", id="t_1", title="Task",
                        assignee="maker", status="blocked", started_at=900,
                        deadline_at=None, artifact_count=None, revision=None, qc=None)
        self.sample = dict(schema_version=1, sampled_at=1000,
                           tasks=[self.row], backlog=None)

    def test_valid(self):
        self.assertEqual(validate_production(self.sample, 1000), self.sample)

    def test_private_metadata_removed(self):
        self.row["body"] = "private"
        self.assertNotIn("body", validate_production(self.sample, 1000)["tasks"][0])

    def test_stale(self):
        self.assertIsNone(validate_production(self.sample, 1046))

    def test_future(self):
        self.assertIsNone(validate_production(self.sample, 997))

    def test_duplicate(self):
        self.sample["tasks"].append(self.row)
        self.assertIsNone(validate_production(self.sample, 1000))

    def test_untrusted_qc(self):
        self.row["qc"] = {"verdict": "pass"}
        self.assertIsNone(validate_production(self.sample, 1000))

    def test_untrusted_artifacts(self):
        self.row["artifact_count"] = 1
        self.assertIsNone(validate_production(self.sample, 1000))

    def test_missing_extension(self):
        self.assertIsNone(validate_production(None, 1000))

    def test_unqualified_backlog(self):
        self.sample["backlog"] = [{"id": "P2", "title": "Future"}]
        self.assertIsNone(validate_production(self.sample, 1000))

    def test_empty_board(self):
        self.sample["tasks"] = []
        self.assertEqual(validate_production(self.sample, 1000)["tasks"], [])
