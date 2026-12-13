"""Owner credential provisioning regressions; no SSH or production state."""
from hashlib import sha256
from pathlib import Path
import tempfile
import unittest

from penny.qc.browser_credentials import BrowserReference, browser_key
from penny.qc.common import canonical_bytes
from penny.qc.private_record import persist_private_record
from scripts.provision_browser_credential import (
    prepare_browser_credential, publish_browser_credential)


class BrowserCredentialProvisionTests(unittest.TestCase):
    def test_exact_staging_then_publication(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory).resolve()
            stage, live, keys = (base / name for name in ("stage", "live", "keys"))
            for path in (stage, live, keys):
                path.mkdir(mode=0o700)
            for name in ("identity", "known_hosts"):
                (keys / name).touch(mode=0o600)
            row = {"schema": "penny.browser-reviewer/v1", "task_id": "held",
                   "link": {"host": "192.0.2.1", "identity": str(keys / "identity"),
                            "known_hosts": str(keys / "known_hosts")}}
            raw = canonical_bytes(row)
            ref = BrowserReference("held", sha256(raw).hexdigest(), live)
            key = browser_key(ref.task_id)
            persist_private_record(stage, key, raw)
            self.assertEqual(prepare_browser_credential(ref, stage,
                             protected_paths=()), raw)
            self.assertFalse((live / (key + ".json")).exists())
            self.assertEqual(publish_browser_credential(ref, raw,
                             protected_paths=()).host, "192.0.2.1")
            self.assertIsNone(prepare_browser_credential(ref, stage,
                              protected_paths=()))
            with self.assertRaises(ValueError):
                publish_browser_credential(ref, b"wrong", protected_paths=())
            with self.assertRaises(ValueError):
                prepare_browser_credential(ref, live, protected_paths=())
            wrong = BrowserReference("held", "0" * 64, live)
            with self.assertRaises(ValueError):
                prepare_browser_credential(wrong, stage, protected_paths=())


if __name__ == "__main__":
    unittest.main()
