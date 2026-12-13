"""Exercise maintenance callback ordering without touching a real gateway."""
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import unittest
from unittest.mock import Mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from bound_owner_alert_step import make_step


class OwnerAlertMaintenanceTests(unittest.TestCase):
    def test_plan_then_apply_use_same_exact_installer_and_task(self):
        with TemporaryDirectory() as folder:
            root=Path(folder).resolve()
            script=root/"scripts/install_owner_alert_route.py"
            script.parent.mkdir()
            script.touch()
            runner=Mock()
            step=make_step(root,root/"backup","owner@example.org","t_195fa06f",run=runner)
            step(False)
            step(True)
            plan,apply=[c.args[0] for c in runner.call_args_list]
            self.assertNotIn("--apply",plan)
            self.assertEqual(apply,plan+["--apply","--backup",str(root/"backup/owner-alert")])
            self.assertIn(str(script),plan)
            self.assertIn("t_195fa06f",plan)
            self.assertTrue(runner.call_args.kwargs["check"])

    def test_bad_scope_never_runs_installer(self):
        runner=Mock()
        for email,task in (("bad","t_195fa06f"),("owner@example.org","t_7ebe22d4")):
            with self.assertRaises(ValueError):
                make_step(Path("/unused"),Path("/unused"),email,task,run=runner)
        runner.assert_not_called()

    def test_shell_defaults_to_plan_and_reuses_existing_installers(self):
        source=(Path(__file__).resolve().parents[1]/"scripts/commission_slim_delivery_mac.sh").read_text()
        self.assertIn('MODE="${3:---plan}"',source)
        self.assertLess(source.index("qualify_native_bound_runtime.sh"),source.index("stage_bound_install.py"))
        self.assertLess(source.index('if [[ "$MODE" = --plan ]]'),source.index("install_bound_held.py"))
        self.assertLess(source.index("install_bound_held.py"),source.index("verify_delivery_commissioning.py"))
        self.assertNotIn("kanban unblock",source)
