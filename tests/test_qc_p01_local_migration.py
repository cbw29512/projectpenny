"""Route-only P01 migration preserves exact owner policy scope."""
import copy
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from migrate_p01_local_qc import candidate, OLD, LOCAL


class LocalP01MigrationTests(unittest.TestCase):
    def setUp(self):
        self.row={"schema":"penny.native-remote-policy/v1","task_id":"t_15b3dc44",
                  "remote":{"credential_sha256":"a"*64},"review":{"worker_id":"nucbox-qc","correction_limit":2},
                  "review_policy":{"model":dict(OLD),"principal":"independent-runner","semantic_map":{"doc":["report"]}},
                  "submission":{"contract_id":"p01-web-source-baseline","contract_version":"2"},
                  "reference":{"source":"unchanged"},"good_root":"/good"}
        self.runtime=Mock()
        self.runtime.validate_policy.side_effect=lambda row,*a,**kw: SimpleNamespace(
            submission=SimpleNamespace(**row["submission"]),remote=row.get("remote"))
    def prepare(self,row):
        return candidate(json.dumps(row).encode(),root=Path("/fixture"),runtime=self.runtime,
                         parse=json.loads,encode=lambda value:json.dumps(value).encode())
    def test_only_route_and_exact_model_change(self):
        expected=copy.deepcopy(self.row)
        expected.pop("remote")
        expected["schema"]="penny.native-policy/v1"
        expected["review"]["worker_id"]="qc"
        expected["review_policy"]["model"]=LOCAL
        raw,policy=self.prepare(self.row)
        self.assertEqual(json.loads(raw),expected)
        self.assertIsNone(policy.remote)
        self.assertEqual(self.runtime.validate_policy.call_count,2)
        replay,_=self.prepare(expected)
        self.assertEqual(json.loads(replay),expected)
    def test_unknown_predecessor_and_contract_refused(self):
        self.row["review_policy"]["model"]["context"]=65536
        with self.assertRaisesRegex(ValueError,"baseline"):
            self.prepare(self.row)
        self.row["review_policy"]["model"]=dict(OLD)
        self.row["submission"]["contract_version"]="1"
        with self.assertRaisesRegex(ValueError,"contract"):
            self.prepare(self.row)
