"""Managed role instructions preserve identity and fail closed on drift."""
import importlib.util
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

PATH=Path(__file__).resolve().parents[1]/"scripts/profile_rules.py"
SPEC=importlib.util.spec_from_file_location("profile_rules",PATH)
MODULE=importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def block(role="penny"):
    return b"\n\n".join((MODULE.BEGIN,("Managed role: "+role+"\nSource revision: "+"a"*40).encode(),
                         b"Test instructions",MODULE.END))


class ProfileRuleTests(unittest.TestCase):
    def test_preserve_original_and_replace_once(self):
        original=b"Original identity\n"
        first=MODULE.compose(original,block(),"penny")
        self.assertTrue(first.startswith(original))
        updated=MODULE.compose(first,block().replace(b"Test instructions",b"Revised"),"penny")
        self.assertTrue(updated.startswith(original))
        self.assertEqual(updated.count(MODULE.BEGIN),1)
        self.assertNotIn(b"Test instructions",updated)
        self.assertEqual(MODULE.compose(updated,block().replace(b"Test instructions",b"Revised"),
                                         "penny"),updated)

    def test_refuse_duplicate_partial_foreign_and_overbudget(self):
        for raw in (MODULE.BEGIN, block("qc"),block()+block(),b"x"*20000):
            with self.subTest(length=len(raw)):
                with self.assertRaises(ValueError):
                    MODULE.compose(raw,block(),"penny")

    def test_exact_loader_output(self):
        expected=MODULE.compose(b"Identity",block(),"penny")
        MODULE.verify_loaded(expected,expected.decode().strip())
        for actual in (None,expected.decode()[:100],expected.decode().strip()+" extra"):
            with self.assertRaises(ValueError):
                MODULE.verify_loaded(expected,actual)

    def test_symlinked_profile_identity_refused(self):
        with TemporaryDirectory() as folder:
            root=Path(folder).resolve()
            (root/"other").write_bytes(b"identity")
            (root/"SOUL.md").symlink_to(root/"other")
            with self.assertRaises(ValueError):
                MODULE.read_soul(root)

    def test_initial_product_guidance_is_in_managed_standards(self):
        root=PATH.parents[1]/"docs/profiles"
        standards=(root/"STANDARDS.md").read_text()
        for name in ("monster coloring books", "WEB Bible puzzles",
                     "children's animation", "Dungeon Court"):
            self.assertIn(name, standards)
        for role in ("penny", "qc"):
            self.assertIn("STANDARDS.md", MODULE.ROLES[role])
        self.assertIn("not as new requirements", standards)

    def test_role_doc_separation(self):
        self.assertNotIn("PENNY_OPERATING_RULES.md",MODULE.ROLES["qc"])
        self.assertNotIn("BUSINESS.md",MODULE.ROLES["qc"])
        self.assertIn("STANDARDS.md",MODULE.ROLES["penny"])
        self.assertIn("STANDARDS.md",MODULE.ROLES["qc"])
