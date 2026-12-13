"""Host inventory is exact baseline plus only the approved protocol delta."""
import unittest
from scripts.verify_browser_host_inventory import inventory, BASE, REV, DELTA, SCRIPTS, LAUNCHERS


class BrowserHostInventoryTests(unittest.TestCase):
    def test_inventory_preserves_original_source_and_narrow_delta(self):
        rows=inventory([*DELTA,"penny/qc/browser_containment.py","penny/__init__.py"])
        self.assertEqual(rows["penny/qc/browser_containment.py"],(BASE,"penny/qc/browser_containment.py"))
        for path in DELTA:
            self.assertEqual(rows[path],(REV,path))
        for path in SCRIPTS:
            self.assertEqual(rows[path],(BASE,path))
        for path in LAUNCHERS:
            self.assertEqual(rows[path],(BASE,"deployment/browser/"+path))

    def test_missing_delta_duplicate_and_unsafe_paths_refused(self):
        for names in ([],[*DELTA,*DELTA], *([*DELTA,path] for path in
                       ("penny/../outside.py","/penny/other.py","penny/./other.py"))):
            with self.subTest(names=names), self.assertRaises(ValueError):
                inventory(names)


if __name__=="__main__":
    unittest.main()
