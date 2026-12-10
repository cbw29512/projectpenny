"""Disposable local tests, not proof of live SSH account or GPU isolation."""
from pathlib import Path
from tempfile import TemporaryDirectory
from time import sleep
import unittest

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
