"""Installed runtime provenance prevents stale dashboard policy validators."""
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from review_metrics_runtime import bind, verify_modules, HERMES_REVISION


class LiveReviewRuntimeTests(TestCase):
    def test_bind_only_installed_pinned_root_before_imports(self):
        with TemporaryDirectory() as tmp:
            home=Path(tmp).resolve()
            root=home/".hermes/hermes-agent"
            root.mkdir(parents=True)
            with patch("review_metrics_runtime.sys.modules",{}), patch("review_metrics_runtime.sys.path",["old"]):
                self.assertEqual(bind(root,home=home,revision=lambda p:HERMES_REVISION),root)
                self.assertEqual(sys.path[0],str(root))
                with self.assertRaises(ValueError):
                    bind(home,home=home,revision=lambda p:HERMES_REVISION)
                with self.assertRaises(ValueError):
                    bind(root,home=home,revision=lambda p:"wrong")
            with patch("review_metrics_runtime.sys.modules",{"penny.qc":object()}):
                with self.assertRaises(ValueError):
                    bind(root,home=home,revision=lambda p:HERMES_REVISION)

    def test_module_location_must_match_native_root(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            file=root/"penny/qc/bound_runtime_policy.py"
            file.parent.mkdir(parents=True)
            file.touch()
            module=SimpleNamespace(__name__="penny.qc.bound_runtime_policy",__file__=str(file))
            verify_modules(root,[module])
            module.__file__=__file__
            with self.assertRaises(ValueError):
                verify_modules(root,[module])
