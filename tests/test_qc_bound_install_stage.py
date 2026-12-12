"""Stage checks must not accept a failed probe or clobber unknown live edits."""
import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import sys
from unittest.mock import patch

PATH = Path(__file__).resolve().parents[1] / "scripts/stage_bound_install.py"
SPEC = importlib.util.spec_from_file_location("stage_bound_install", PATH)
MODULE = importlib.util.module_from_spec(SPEC)
with patch.object(sys, "path", [str(PATH.parent), *sys.path]):
    SPEC.loader.exec_module(MODULE)


class BoundInstallStageTests(unittest.TestCase):
    def test_exact_pass_log_only(self):
        with TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            log = root / "native.log"
            company = root / "company.log"
            company.write_text(json.dumps(MODULE.COMPANY_PASS) + "\n")
            (root / "remote-company.log").write_text(json.dumps(MODULE.REMOTE_COMPANY_PASS) + "\n")
            log.write_text("INFO: probe\n" + json.dumps(MODULE.PASS) + "\n")
            self.assertEqual(len(MODULE.verify_pass(root)), 64)
            for record in ({"status": "passed"}, {**MODULE.PASS, "native_cycles": 1},
                           {**MODULE.PASS, "live_containment": True}):
                log.write_text(json.dumps(record) + "\n")
                with self.assertRaisesRegex(ValueError, "qualification"):
                    MODULE.verify_pass(root)

    def test_company_learning_evidence_is_required(self):
        with TemporaryDirectory() as directory:
            root=Path(directory).resolve()
            (root/"native.log").write_text(json.dumps(MODULE.PASS)+"\n")
            with self.assertRaises((ValueError, FileNotFoundError)):
                MODULE.verify_pass(root)
            (root/"company.log").write_text(json.dumps({**MODULE.COMPANY_PASS,"next_assignment_learning":False})+"\n")
            with self.assertRaisesRegex(ValueError,"qualification"):
                MODULE.verify_pass(root)

    def test_remote_company_evidence_is_required(self):
        with TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            (root/"native.log").write_text(json.dumps(MODULE.PASS)+"\n")
            (root/"company.log").write_text(json.dumps(MODULE.COMPANY_PASS)+"\n")
            with self.assertRaises((ValueError, FileNotFoundError)):
                MODULE.verify_pass(root)
            remote = root/"remote-company.log"
            remote.write_text(json.dumps({**MODULE.REMOTE_COMPANY_PASS,
                                          "defect_rework":False})+"\n")
            with self.assertRaisesRegex(ValueError, "remote-company"):
                MODULE.verify_pass(root)
            remote.write_text(json.dumps(MODULE.REMOTE_COMPANY_PASS)+"\n")
            self.assertEqual(len(MODULE.verify_pass(root)),64)
            remote.write_text(remote.read_text()+remote.read_text())
            with self.assertRaisesRegex(ValueError,"remote-company"):
                MODULE.verify_pass(root)

    def test_unknown_live_edit_is_not_replaced(self):
        self.assertEqual(MODULE.choose_live("tools.py", b"base", [b"base"], b"new"),
                         "replace-in-maintenance")
        self.assertEqual(MODULE.choose_live("tools.py", b"new", [b"base"], b"new"),
                         "already-staged")
        with self.assertRaisesRegex(ValueError, "preserve"):
            MODULE.choose_live("tools.py", b"local edit", [b"base"], b"new")

    def test_prior_qualified_exact_variant_and_unknown_edit(self):
        from bound_native_variants import extend_prior_variants, PRIOR_QUALIFIED
        with TemporaryDirectory() as directory:
            root=Path(directory).resolve()
            variants={"gateway.py":[b"base",b"new"]}
            with patch("bound_native_variants.subprocess.run") as ancestor, \
                 patch("bound_native_variants.build_variants",
                       return_value={"gateway.py":[b"base",b"prior"]}):
                extend_prior_variants(root,root,root,"new-revision",variants,
                    pin="pinned",targets=("gateway.py",),patches=("fixture",))
                self.assertEqual(ancestor.call_count,len(PRIOR_QUALIFIED))
                for call, revision in zip(ancestor.call_args_list, PRIOR_QUALIFIED):
                    self.assertIn("--is-ancestor",call.args[0])
                    self.assertIn(revision,call.args[0])
                self.assertIn("517fa7ddbe47e79b1233c364ea584ef11efc65a7",PRIOR_QUALIFIED)
                # Exact owner-qualified installed baseline, not an abbreviated or mistyped SHA.
                self.assertIn("c009cd3c3959dc3ab1d93d461f1bf601c025ae50",PRIOR_QUALIFIED)
            self.assertEqual(MODULE.choose_live("gateway.py",b"prior",variants["gateway.py"],b"new"),
                             "replace-in-maintenance")
            with self.assertRaisesRegex(ValueError,"preserve"):
                MODULE.choose_live("gateway.py",b"prior with local edits",variants["gateway.py"],b"new")

    def test_symlinked_evidence_is_refused(self):
        with TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            other = root / "other"
            other.write_text(json.dumps(MODULE.PASS))
            (root / "native.log").symlink_to(other)
            with self.assertRaisesRegex(ValueError, "Unsafe"):
                MODULE.verify_pass(root)
