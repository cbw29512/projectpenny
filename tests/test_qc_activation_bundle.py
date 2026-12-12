"""Offline verification of protected activation bundle integrity."""
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from penny.qc.activation_bundle import validate_bundle
from penny.qc.activation_gate import EVIDENCE_KEYS


class ActivationBundleTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.config = self.root / "proxy.json"
        self.config.write_bytes(b"{}")
        self.token = self.root / "token"
        self.token.write_text("a" * 64)
        self.record = {"evidence": {}}
        for name in EVIDENCE_KEYS:
            raw = json.dumps({"fixture": name}).encode()
            (self.root / (name + ".json")).write_bytes(raw)
            self.record["evidence"][name] = sha256(raw).hexdigest()
        (self.root / "activation.json").write_text(json.dumps(self.record))

    def validate(self):
        with patch("penny.qc.activation_bundle.load_settings",
                   return_value=(18883, Mock(), 30)), patch(
                   "penny.qc.activation_bundle.validate_activation",
                   return_value="synthetic-approval") as gate:
            result = validate_bundle(self.root, self.config, self.token, self.root)
            gate.assert_called_once()
            return result

    def test_exact_evidence(self):
        self.assertEqual(self.validate(), "synthetic-approval")

    def test_missing_evidence(self):
        (self.root / "reviewer_containment.json").unlink()
        with self.assertRaises(FileNotFoundError):
            self.validate()

    def test_modified_evidence(self):
        (self.root / "held_lifecycle.json").write_text("{}")
        with self.assertRaises(ValueError):
            self.validate()
