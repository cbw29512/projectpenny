"""Exact P01 candidate assembly tests; no live model, credentials or DB writes."""
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest
from unittest.mock import patch

from penny.qc.adapter_config import AdapterConfig
from penny.qc.p01_policy_candidate import prepare_candidate
from penny.qc.p01_web_contract import PATHS, CHECKS, CONTRACT_ID
from penny.qc.p01_web_baseline import SOURCE
from penny.qc.p01_reviewed_tests import TEST, EXTRACTOR
from test_qc_p01_scripture_check import P01Tests
from test_qc_request import LIMITS


class CandidateTests(unittest.TestCase):
    def setUp(self):
        folder=TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root=Path(folder.name).resolve()
        self.root=root/"policy"
        self.root.mkdir(mode=0o700)
        db=root/"board.db"
        db.touch()
        self.deployment={"db":str(db),"limits":asdict(LIMITS),
            "model":asdict(AdapterConfig("synthetic","c"*64,8192,True,20000,2048,20000,30)),
            "principal":"fixture","correction_limit":2}
        for key in ("workspace","archive_root","log_root","receipt_root","good_root"):
            p=root/key
            p.mkdir(mode=0o700)
            self.deployment[key]=str(p)
        self.artifacts={p:b"synthetic" for p in PATHS}
        fixture=P01Tests()
        fixture.setUp()
        self.comparison=fixture.ref
        self.source=self.artifacts[SOURCE]
        self.pins={TEST:sha256(self.artifacts[TEST]).hexdigest(),
                   EXTRACTOR:sha256(self.artifacts[EXTRACTOR]).hexdigest()}

    def prepare(self):
        with patch("penny.qc.p01_policy_candidate.SOURCE_SHA",sha256(self.source).hexdigest()), \
             patch("penny.qc.p01_policy_candidate.COMPARISON_SHA",sha256(self.comparison).hexdigest()), \
             patch("penny.qc.p01_policy_candidate.APPROVED_CODE",self.pins):
            return json.loads(prepare_candidate(deployment=self.deployment,artifacts=self.artifacts,
                source=self.source,comparison=self.comparison,credential_sha256="e"*64,
                policy_root=self.root))

    def test_candidate_exact_scope_not_published(self):
        row=self.prepare()
        self.assertEqual(row["submission"]["contract_id"],CONTRACT_ID)
        self.assertEqual(set(row["submission"]["approved_paths"]),PATHS)
        self.assertEqual(set(row["review_policy"]["required_check_ids"]),CHECKS)
        self.assertEqual(row["remote"],{"credential_sha256":"e"*64})
        self.assertEqual(row["review"]["worker_id"],"nucbox-qc")
        self.assertEqual(list(self.root.iterdir()),[])
 
    def test_migration_validated_by_real_runtime_policy(self):
        # Build a full P01 fixture via the existing pinned contract builder.
        # Do not substitute a mocked validate_policy for the actual validator.
        from penny.qc import bound_runtime_policy
        from penny.qc.common import canonical_bytes
        from penny.qc.ollama_transport import strict_json
        import sys
        with patch.object(sys,"path",[str(Path(__file__).resolve().parents[1]/"scripts"),*sys.path]):
            from migrate_p01_local_qc import candidate, OLD, LOCAL
        self.deployment["model"]=dict(OLD)
        row=self.prepare()
        raw=canonical_bytes(row)
        desired,policy=candidate(raw,root=self.root,runtime=bound_runtime_policy,
            parse=strict_json,encode=canonical_bytes)
        expected=strict_json(raw)
        del expected["remote"]
        expected["schema"]="penny.native-policy/v1"
        expected["review"]["worker_id"]="qc"
        expected["review_policy"]["model"]=dict(LOCAL)
        self.assertEqual(strict_json(desired),expected)
        self.assertIsNone(policy.remote)
        self.assertEqual(asdict(policy.review_policy.model),LOCAL)
        self.assertEqual(policy.review.worker_id,"qc")
        self.assertEqual(list(self.root.iterdir()),[])
        replay,_=candidate(desired,root=self.root,runtime=bound_runtime_policy,
            parse=strict_json,encode=canonical_bytes)
        self.assertEqual(replay,desired)

    def test_modified_code_and_missing_artifacts_rejected(self):
        self.artifacts[TEST]=b"changed"
        with self.assertRaisesRegex(ValueError,"script changed"):
            self.prepare()
        del self.artifacts[TEST]
        with self.assertRaisesRegex(ValueError,"artifact inventory"):
            self.prepare()

    def test_missing_model_or_overlapping_evidence_rejected(self):
        self.deployment["archive_root"]=self.deployment["workspace"]
        with self.assertRaisesRegex(ValueError,"overlap"):
            self.prepare()
        del self.deployment["model"]
        with self.assertRaises(ValueError):
            self.prepare()


if __name__=="__main__":
    unittest.main()
