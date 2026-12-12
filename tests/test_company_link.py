"""Synthetic reply qualification; no actual SSH connection in CI."""
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

path = Path(__file__).resolve().parents[1] / "scripts/qualify_company_link.py"
spec = importlib.util.spec_from_file_location("qualify_company_link",path)
link = importlib.util.module_from_spec(spec)
spec.loader.exec_module(link)


class CompanyLinkTests(unittest.TestCase):
    def setUp(self):
        self.nonce = b"a"*64
        self.row = {"schema":link.SCHEMA,"platform":"darwin","user":"operator",
                    "challenge_sha256":sha256(self.nonce).hexdigest(),"checked_at":100}

    def validate(self,row):
        return link.validate_reply(json.dumps(row).encode(),self.nonce,"operator",
                                   sent_at=100,received_at=101,max_skew=2)

    def test_exact_reply(self):
        self.assertEqual(self.validate(self.row),self.row)

    def test_bad_identity_challenge_and_time(self):
        for change in ({"user":"other"},{"platform":"linux"},
                       {"challenge_sha256":"b"*64},{"checked_at":104},
                       {"checked_at":True},{"extra":1}):
            with self.subTest(change=change),self.assertRaises(ValueError):
                self.validate({**self.row,**change})

    def test_fixed_ssh_options_and_round_trip(self):
        with TemporaryDirectory() as directory:
            key = Path(directory)/"fixture"
            key.touch()
            with patch.object(link.secrets,"token_hex",return_value="a"*64), \
                 patch.object(link,"time",side_effect=(100,101)), \
                 patch.object(link.subprocess,"run",return_value=SimpleNamespace(
                     returncode=0,stdout=json.dumps(self.row).encode())) as execute:
                result = link.probe("mac.example","operator",key)
                self.assertEqual(result["status"],"passed")
                self.assertFalse(result["production_authorized"])
                command = execute.call_args.args[0]
                self.assertIn("StrictHostKeyChecking=yes",command)
                self.assertIn("ClearAllForwardings=yes",command)
                self.assertEqual(execute.call_args.kwargs["input"],self.nonce)
                self.assertEqual(execute.call_args.kwargs["timeout"],15)

    def test_ssh_failure_cannot_be_success(self):
        with TemporaryDirectory() as directory:
            key = Path(directory)/"fixture"
            key.touch()
            with patch.object(link.subprocess,"run",return_value=SimpleNamespace(
                    returncode=255,stdout=b"")):
                with self.assertRaises(RuntimeError):
                    link.probe("mac.example","operator",key)
