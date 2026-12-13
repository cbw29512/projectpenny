"""Offline backup, restoration and foreign-byte rejection."""
from pathlib import Path
import json
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from hashlib import sha256

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
from active_screen_install import install, restore
from stage_active_command_center import replace


class ActiveScreenTests(unittest.TestCase):
    def test_install_and_restore(self):
        with TemporaryDirectory() as temp:
            root, work = Path(temp)/"root", Path(temp)/"work"
            root.mkdir()
            (work/"stage").mkdir(parents=True)
            (root/"old").write_bytes(b"old")
            (work/"stage/old").write_bytes(b"new")
            (work/"stage/added").write_bytes(b"added")
            (work/"files.json").write_text(json.dumps(["old","added"]))
            with patch("active_screen_install.ORIGINALS", {"old":sha256(b"old").hexdigest()}):
                install(root,work)
            self.assertEqual((root/"old").read_bytes(),b"new")
            self.assertEqual((root/"added").read_bytes(),b"added")
            restore(root,work)
            self.assertEqual((root/"old").read_bytes(),b"old")
            self.assertFalse((root/"added").exists())

    def test_changed_predecessor_refused(self):
        with TemporaryDirectory() as temp:
            root,work=Path(temp)/"root",Path(temp)/"work"
            root.mkdir()
            work.mkdir()
            (root/"old").write_bytes(b"foreign")
            (work/"files.json").write_text('["old"]')
            with patch("active_screen_install.ORIGINALS", {"old":sha256(b"old").hexdigest()}):
                with self.assertRaises(ValueError):
                    install(root,work)
            self.assertEqual((root/"old").read_bytes(),b"foreign")

    def test_exact_anchor(self):
        self.assertEqual(replace("a b","a","c"),"c b")
        for value in ("b","a a"):
            with self.assertRaises(ValueError):
                replace(value,"a","c")
