import unittest
from unittest.mock import patch
from penny.runtime.production_export import normalize_tasks, read_board


class ProductionExportTests(unittest.TestCase):
    def setUp(self):
        self.raw = {"id":"t_fixture","title":"Verify input","assignee":"maker",
                    "status":"blocked","started_at":900,"max_runtime_seconds":1800,
                    "body":"private content","workspace_path":"/private",
                    "result":"private result","session_id":None}

    def test_allowlist(self):
        row = normalize_tasks([self.raw], "fixture", 1000)[0]
        self.assertEqual(row["status"], "blocked")
        self.assertEqual(row["started_at"], 900)
        for name in ("body","workspace_path","result","session_id"):
            self.assertNotIn(name,row)

    def test_unknown_evidence(self):
        row = normalize_tasks([self.raw], "fixture", 1000)[0]
        for field in ("deadline_at","artifact_count","revision","qc"):
            self.assertIsNone(row[field])

    def test_duplicate(self):
        with self.assertRaises(ValueError):
            normalize_tasks([self.raw,self.raw],"fixture",1000)

    def test_oversize(self):
        with self.assertRaises(ValueError):
            normalize_tasks([self.raw]*201,"fixture",1000)

    def test_future_timestamp(self):
        with self.assertRaises(ValueError):
            normalize_tasks([{**self.raw,"started_at":1001}],"fixture",1000)

    def test_unassigned(self):
        row=normalize_tasks([{**self.raw,"assignee":None}],"fixture",1000)[0]
        self.assertEqual(row["assignee"],"Unassigned")

    def test_empty(self):
        self.assertEqual(normalize_tasks([],"fixture",1000),[])

    @patch("penny.runtime.production_export.subprocess.run", side_effect=TimeoutError)
    def test_failed_cli(self, run):
        self.assertIsNone(read_board("/fixture/penny","fixture"))

    def test_invalid_board(self):
        self.assertIsNone(read_board("/fixture/penny","--invalid"))

    def test_malformed_runtime(self):
        with self.assertRaises(ValueError):
            normalize_tasks([{**self.raw,"max_runtime_seconds":True}],"fixture",1000)


if __name__ == "__main__":
    unittest.main()
