"""Local synthetic boundary checks; no credentials, network or database calls."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from penny.mailbox.collector_boundary import isolated_ledger
from penny.mailbox import collector
from penny.mailbox.__main__ import main as mailbox_main


class CollectorBoundaryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.receipts = self.root / "receipts"
        self.receipts.mkdir(mode=0o700)
        self.config = self.root / "collector.json"
        self.config.write_text("{}")
        self.config.chmod(0o600)

    def test_separate_receipts_preserve_existing_ledger(self):
        ledger = isolated_ledger(self.receipts, self.config)
        key = str(uuid4())
        with ledger.locked():
            ledger.put("inbox", key, {"synthetic": True})
        self.assertEqual(isolated_ledger(self.receipts, self.config).read("inbox", key),
                         {"synthetic": True})

    def test_refuse_colocated_credentials(self):
        for name in ("github.token", "mailbox.json", "operator.json"):
            entry = self.receipts / name
            entry.write_text("synthetic")
            with self.assertRaises(PermissionError):
                isolated_ledger(self.receipts, self.config)
            self.assertEqual(entry.read_text(), "synthetic")
            entry.unlink()

    def test_refuse_broken_credential_symlink_and_nested_config(self):
        (self.receipts / "github.token").symlink_to(self.root / "missing")
        with self.assertRaises(PermissionError):
            isolated_ledger(self.receipts, self.config)
        (self.receipts / "github.token").unlink()
        nested = self.receipts / "collector.json"
        nested.write_text("{}")
        with self.assertRaises(PermissionError):
            isolated_ledger(self.receipts, nested)

    def test_collector_refuses_legacy_root_before_database(self):
        (self.receipts / "github.token").write_text("synthetic")
        with patch("sys.argv", ["collector", "--root", str(self.receipts),
                                "--config", str(self.config)]), \
                patch("penny.mailbox.collector.load_config") as load:
            self.assertEqual(collector.main(), 1)
            load.assert_not_called()

    def test_collector_requires_explicit_root(self):
        with patch("sys.argv", ["collector", "--config", str(self.config)]):
            with self.assertRaises(SystemExit) as error:
                collector.main()
        self.assertEqual(error.exception.code, 2)

    def test_manual_poll_accepts_separate_transport_or_legacy(self):
        transport = self.root / "transport"
        transport.mkdir(mode=0o700)
        for extra, expected in (([], self.receipts),
                                (["--transport-root", str(transport)], transport)):
            with patch("penny.mailbox.github.GitHub") as github:
                github.return_value.poll.return_value = []
                self.assertEqual(mailbox_main(["--root", str(self.receipts),
                                               *extra, "poll"]), 0)
                github.assert_called_once_with(expected)
