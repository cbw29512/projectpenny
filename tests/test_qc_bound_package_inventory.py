"""Deployment inventory must contain all required client-side Research modules."""
from pathlib import Path
import sys
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
from bound_package_inventory import COMPANY, package_paths

RESEARCH_CLIENT = frozenset(
    "penny/runtime/research_"+name+".py" for name in
    ("capture","exchange","inference","pipe","prompt","route","ssh","wire"))


class PackageInventoryTests(unittest.TestCase):
    def setUp(self):
        self.paths = {"penny/qc/common.py"}
        self.paths.update("penny/runtime/"+name+".py" for name in COMPANY)
        self.paths.update(RESEARCH_CLIENT)
        self.paths.update(("penny/runtime/research_entrypoint.py",
                           "penny/runtime/research_target.py"))

    def inventory(self):
        with patch("bound_package_inventory.subprocess.check_output",
                   return_value=("\n".join(sorted(self.paths))+"\n").encode()):
            return set(package_paths(Path("/fixture"),"a"*40))

    def test_all_client_dependencies_included_without_target_only_modules(self):
        names = self.inventory()
        self.assertTrue(RESEARCH_CLIENT.issubset(names))
        self.assertNotIn("penny/runtime/research_entrypoint.py", names)
        self.assertNotIn("penny/runtime/research_target.py", names)

    def test_each_missing_client_dependency_refuses_staging(self):
        for name in RESEARCH_CLIENT | {"penny/runtime/proposal_event_history.py"}:
            with self.subTest(name=name):
                self.paths.remove(name)
                try:
                    with self.assertRaisesRegex(ValueError, "incomplete"):
                        self.inventory()
                finally:
                    self.paths.add(name)

    def test_exact_client_package_imports_without_full_repository(self):
        # Construct only the deployment package, with no other Penny modules
        # available to the interpreter. This catches hidden import dependencies.
        repo = Path(__file__).resolve().parents[1]
        selected = list((repo/"penny/qc").glob("*.py"))
        selected += [repo/"penny/runtime"/(name+".py") for name in COMPANY]
        with TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            for source in selected:
                target = root/source.relative_to(repo)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, target)
            code = """
import sys
from pathlib import Path
root = Path(sys.argv[1])
sys.path.insert(0, str(root))
from penny.runtime import bound_proposal_gateway, research_route, bound_company
for name, module in list(sys.modules.items()):
    if name.startswith("penny.") and getattr(module, "__file__", None):
        assert Path(module.__file__).resolve().is_relative_to(root), name
"""
            result = subprocess.run(
                [sys.executable,"-I","-B","-c",code,str(root)],
                cwd=root,capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)
