"""Local command contract tests; no network or database."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, SimpleNamespace
from uuid import uuid4

from penny.mailbox.permit_cli import main


class PermitCliTests(unittest.TestCase):
    def test_explicit_confirmation_required(self):
        with self.assertRaises(SystemExit) as exc:
            main(["arm",str(uuid4()),"--sha256","a"*64,"--reviewer",str(uuid4())])
        self.assertEqual(exc.exception.code,2)

    @patch("penny.mailbox.permit_cli.revoke")
    @patch("penny.mailbox.permit_cli.load_config")
    @patch("penny.mailbox.permit_cli.Ledger")
    def test_revoke_independent_of_local_ledger(self,ledger,config,revoke):
        key=uuid4()
        config.return_value=SimpleNamespace(dsn="synthetic")
        revoke.return_value=True
        self.assertEqual(main(["revoke",str(key),"--confirm"]),0)
        revoke.assert_called_once_with("synthetic",key,confirmed=True)
        ledger.assert_not_called()

    @patch("penny.mailbox.permit_cli.load_config")
    def test_invalid_message_uuid_refused_before_database(self,config):
        self.assertEqual(main(["reconcile","invalid"]),1)
        config.assert_not_called()

    @patch("penny.mailbox.permit_cli.arm")
    @patch("penny.mailbox.permit_cli.load_config")
    def test_exact_review_args_forwarded(self,config,arm):
        key,reviewer=uuid4(),uuid4()
        config.return_value=SimpleNamespace(dsn="synthetic")
        with tempfile.TemporaryDirectory() as root:
            self.assertEqual(main(["--root",root,"arm",str(key),"--sha256","b"*64,
                    "--reviewer",str(reviewer),"--seconds","600","--confirm"]),0)
        args,kwargs=arm.call_args
        self.assertEqual((args[0],*args[2:]),("synthetic",str(key),"b"*64,reviewer,600))
        self.assertEqual(kwargs,{"confirmed":True})
