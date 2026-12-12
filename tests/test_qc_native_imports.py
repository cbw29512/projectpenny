"""Cold imports must work in independent interpreters, regardless of entry point."""
from pathlib import Path
import subprocess
import sys
import unittest


class NativeImportTests(unittest.TestCase):
    def test_cold_entrypoints(self):
        root=Path(__file__).resolve().parents[1]
        for module in ("penny.qc.bound_runtime_policy","penny.qc.bound_runtime",
                       "penny.qc.production_learning","penny.qc.inspection_learning",
                       "penny.qc.product_review_worker","penny.runtime.bound_proposal_gateway"):
            with self.subTest(module=module):
                # A fresh interpreter prevents earlier imports from masking a cycle.
                result=subprocess.run([sys.executable,"-c","import "+module],
                    cwd=root,capture_output=True,text=True,timeout=30)
                self.assertEqual(result.returncode,0,result.stderr)
