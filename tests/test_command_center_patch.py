import unittest
from scripts.production_patch import patch_source


class CommandCenterPatchTests(unittest.TestCase):
    def test_fresh_handler_gets_command_center_routes(self):
        result = patch_source("handler", "ASSETS = {\n}\n")
        self.assertIn('"/command-center": (ROOT / "kiosk/command-center.html"', result)
        self.assertIn('"/command-center-monitor.mjs":', result)
        self.assertIn('"/command-center.css":', result)

    def test_existing_production_routes_are_preserved(self):
        source = ('ASSETS = {\n'
          '    "/production": (ROOT / "kiosk/production.html", "text/html; charset=utf-8"),\n'
          '    "/production-monitor.mjs": (ROOT / "kiosk/production-monitor.mjs", "text/javascript; charset=utf-8"),\n'
          '}\n')
        result = patch_source("handler", source)
        self.assertIn('"/production": (ROOT / "kiosk/production.html"', result)
        self.assertIn('"/command-center": (ROOT / "kiosk/command-center.html"', result)
        self.assertEqual(result.count('"/production-monitor.mjs":'), 1)

    def test_second_application_fails_closed(self):
        with self.assertRaises(ValueError):
            patch_source("handler", 'ASSETS = {\n    "/command-center-monitor.mjs": value,\n}\n')

    def test_unexpected_existing_route_is_not_overwritten(self):
        with self.assertRaises(ValueError):
            patch_source("handler", 'ASSETS = {\n    "/command-center": custom_target,\n}\n')
