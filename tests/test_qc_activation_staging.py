"""Exercise private activation staging, including immutable evidence failures."""
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
import stage_qc_activation_bundle as staging
from penny.qc.activation_gate import EVIDENCE_KEYS
from penny.qc.common import canonical_bytes


class ActivationStagingTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.root.chmod(0o700)
        self.destination = self.root/"activation"
        self.config = self.write("proxy.json",b"synthetic configuration")
        self.token = self.write("token",b"synthetic token")
        self.report = self.write("report.jsonl",b"synthetic report\n")
        self.report_sha = sha256(self.report.read_bytes()).hexdigest()
        self.evidence = {}
        for name in EVIDENCE_KEYS:
            path = self.write(name+".json",canonical_bytes({"fixture":name}))
            self.evidence[name] = (path,sha256(path.read_bytes()).hexdigest())

    def write(self,name,raw):
        path = self.root/name
        path.write_bytes(raw)
        path.chmod(0o600)
        return path

    def stage(self,*,runtime="a"*64):
        # These are synthetic fixtures; actual runtime/report verification
        # remains mandatory through the same production functions.
        with patch.object(staging,"PUBLIC_SHA",self.report_sha), \
             patch.object(staging,"staged_config",return_value=object()), \
             patch.object(staging,"runtime_fingerprint",side_effect=[runtime,"a"*64]), \
             patch.object(staging,"verify_report",return_value={"report_sha256":self.report_sha}), \
             patch.object(staging,"validate_bundle") as validate:
            result = staging.stage(self.destination,"fixture-review",self.report,
                self.evidence,config_path=self.config,token_path=self.token,
                runtime_root=self.root)
            validate.assert_called_once()
            return result

    def test_complete_bundle_contains_exact_records_and_no_token(self):
        key = self.stage()
        raw = (self.destination/"activation.json").read_bytes()
        self.assertEqual(sha256(raw).hexdigest(),key)
        row = json.loads(raw)
        self.assertEqual(row["evidence"],{name:key for name,(_,key) in self.evidence.items()})
        self.assertEqual((self.destination/"semantic-report.jsonl").read_bytes(),
                         self.report.read_bytes())
        self.assertFalse((self.destination/"token").exists())
        self.assertEqual(self.destination.stat().st_mode & 0o777,0o700)
        self.assertTrue(all(p.stat().st_mode & 0o777 == 0o600
                            for p in self.destination.iterdir()))
        with self.assertRaises(ValueError):
            self.stage()

    def test_modified_evidence_or_runtime_fails_without_publication(self):
        path,_ = self.evidence["held_lifecycle"]
        original = path.read_bytes()
        path.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError,"Approval evidence changed"):
            self.stage()
        self.assertFalse(self.destination.exists())
        path.write_bytes(original)
        with self.assertRaisesRegex(ValueError,"runtime differs"):
            self.stage(runtime="b"*64)
        self.assertFalse(self.destination.exists())

    def test_symlink_and_public_evidence_refused(self):
        path,key = self.evidence["target_resources"]
        path.chmod(0o644)
        with self.assertRaisesRegex(ValueError,"Unsafe approval"):
            self.stage()
        path.chmod(0o600)
        symlink = self.root/"alias.json"
        symlink.symlink_to(path)
        self.evidence["target_resources"] = (symlink,key)
        with self.assertRaisesRegex(ValueError,"Noncanonical"):
            self.stage()
        self.assertFalse(self.destination.exists())


if __name__=="__main__":
    unittest.main()
