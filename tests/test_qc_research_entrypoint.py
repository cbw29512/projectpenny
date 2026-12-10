"""Disposable local tests, not proof of live SSH account or GPU isolation."""
from pathlib import Path
from tempfile import TemporaryDirectory
from time import sleep
import unittest
from unittest.mock import patch
from penny.runtime import research_entrypoint as endpoint

from penny.runtime.research_entrypoint import admission, deadline, load_config


class ResearchEndpointTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.root.chmod(0o700)

    def test_busy_endpoint_refuses_second_admission_and_releases_afterward(self):
        with admission(self.root):
            with self.assertRaises(BlockingIOError):
                with admission(self.root):
                    self.fail("Competing request acquired the same slot")
        with admission(self.root):
            pass

    def test_busy_endpoint_does_not_read_stale_configuration(self):
        # A pending model switch holds the same admission slot. The
        # endpoint must not load config or enter inference before it owns it.
        args = ["research", "--config", "/protected/model.json",
                "--state", str(self.root)]
        with admission(self.root), \
             patch("sys.argv", args), \
             patch.object(endpoint.os, "getuid", return_value=self.root.stat().st_uid or 1000), \
             patch.object(endpoint, "load_config") as load, \
             patch.object(endpoint, "serve_once") as serve:
            # Root CI runners have a distinct directory UID; mock admission
            # explicitly in that case to avoid testing a different boundary.
            if self.root.stat().st_uid == 0:
                with patch.object(endpoint, "admission", side_effect=BlockingIOError):
                    self.assertEqual(endpoint.main(), 1)
            else:
                self.assertEqual(endpoint.main(), 1)
            load.assert_not_called()
            serve.assert_not_called()

    def test_unsafe_lock_refused(self):
        outside = self.root/"other"
        outside.write_text("preserve")
        (self.root/"research.lock").symlink_to(outside)
        with self.assertRaises(OSError):
            with admission(self.root):
                self.fail("Symlink lock admitted")
        self.assertEqual(outside.read_text(), "preserve")

    def test_unprotected_config_ancestry_refused(self):
        parent = self.root/"writable"
        parent.mkdir()
        parent.chmod(0o777)
        cfg = parent/"model.json"
        cfg.write_text("{}")
        with self.assertRaisesRegex(ValueError, "ancestry"):
            load_config(cfg)

    def test_configuration_symlink_refused(self):
        cfg = self.root/"model.json"
        cfg.write_text("{}")
        alias = self.root/"alias"
        alias.symlink_to(cfg)
        with self.assertRaisesRegex(ValueError, "Noncanonical"):
            load_config(alias)

    def test_target_total_deadline_interrupts_wait(self):
        with self.assertRaisesRegex(TimeoutError, "target deadline"):
            with deadline(1):
                sleep(10)
