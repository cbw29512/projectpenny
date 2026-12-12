"""Offline source-only deployment checks; never stop a gateway."""
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import install_producer_guidance_held as installer


class ProducerGuidanceInstallTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name).resolve()
        self.live, self.source = root / "live", root / "source"
        self.old = b"x = 1\n"
        self.new = (ROOT / installer.NAME).read_bytes()
        self.put(self.live, installer.NAME, self.old)
        self.put(self.source, installer.NAME, self.new)
        self.put(self.live, "tools/kanban_tools.py",
                 b"kanban_request_review submit_bound_producer")
        self.put(self.live, "tools/kanban_tools_schemas.py",
                 b"kanban_request_review")
        self.put(self.live, "gateway/session_kanban.py",
                 b"bound_production_context")
        before = patch.object(installer, "BEFORE", installer.blob(self.old))
        before.start()
        self.addCleanup(before.stop)

    @staticmethod
    def put(root, name, raw):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)

    def test_exact_delta_and_already_installed(self):
        self.assertEqual(installer.blob(self.new), installer.AFTER)
        row, = installer.plan(self.live, self.source)
        self.assertEqual(row[:3], (installer.NAME, self.old, self.new))
        self.put(self.live, installer.NAME, self.new)
        row, = installer.plan(self.live, self.source)
        self.assertEqual(row[1], row[2])

    def test_exact_previous_guidance_is_an_allowed_predecessor(self):
        previous = b"previous qualified guidance fixture\n"
        self.put(self.live, installer.NAME, previous)
        with patch.object(installer, "PRIOR_GUIDANCE", installer.blob(previous)):
            row, = installer.plan(self.live, self.source)
            self.assertEqual(row[:3], (installer.NAME, previous, self.new))

    def test_last_qualified_guidance_is_an_allowed_predecessor(self):
        previous = b"last qualified guidance fixture\n"
        self.put(self.live, installer.NAME, previous)
        with patch.object(installer, "LAST_GUIDANCE", installer.blob(previous)):
            row, = installer.plan(self.live, self.source)
            self.assertEqual(row[:3], (installer.NAME, previous, self.new))

    def test_unknown_installed_source_refused(self):
        self.put(self.live, installer.NAME, b"x = 2\n")
        with self.assertRaisesRegex(ValueError, "Unexpected installed"):
            installer.plan(self.live, self.source)

    def test_modified_candidate_refused(self):
        self.put(self.source, installer.NAME, b"x = 3\n")
        with self.assertRaisesRegex(ValueError, "Unexpected qualified"):
            installer.plan(self.live, self.source)

    def test_missing_native_route_refused(self):
        for name in ("tools/kanban_tools.py", "tools/kanban_tools_schemas.py",
                     "gateway/session_kanban.py"):
            original = (self.live / name).read_bytes()
            self.put(self.live, name, b"unrelated")
            with self.assertRaisesRegex(ValueError, "native review route"):
                installer.plan(self.live, self.source)
            self.put(self.live, name, original)
