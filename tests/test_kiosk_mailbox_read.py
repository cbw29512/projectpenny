"""Local projection read checks; no live database, server or credentials."""
import json
import tempfile
import unittest
from pathlib import Path

from penny.runtime.kiosk_mailbox import mailbox_snapshot, LIMIT


class KioskMailboxReadTests(unittest.TestCase):
    def test_valid_projection_exact_bytes(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "state.json"
            raw = json.dumps({"schema": "penny-kiosk-mailbox/v1",
                              "sampled_at": 1, "rows": []}).encode()
            path.write_bytes(raw)
            self.assertEqual(mailbox_snapshot(path), raw)

    def test_invalid_or_oversized_projection_refused(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "state.json"
            for raw in (b"", b"{}", b"x" * (LIMIT+1)):
                path.write_bytes(raw)
                with self.assertRaises(ValueError):
                    mailbox_snapshot(path)

    def test_missing_and_symlink_refused(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "state.json"
            with self.assertRaises(FileNotFoundError):
                mailbox_snapshot(path)
            source = Path(root) / "other"
            source.write_text("{}")
            path.symlink_to(source)
            with self.assertRaises(OSError):
                mailbox_snapshot(path)
