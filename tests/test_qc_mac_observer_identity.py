"""Offline launch identity constraints for the existing observer."""
import getpass
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
from mac_observer_identity import LABEL, resolve_observer, running_pid


class MacObserverIdentityTests(unittest.TestCase):
    def test_direct_identity_and_reject_wrapper(self):
        with TemporaryDirectory() as directory:
            home = Path(directory).resolve()
            collector = home/"dashboard/studio/collector.py"
            collector.parent.mkdir(parents=True)
            collector.touch()
            python = home/"python3"
            python.touch(mode=0o700)
            user = getpass.getuser()
            plist = {"Label": LABEL, "UserName": user,
                     "ProgramArguments": [str(python), "-u", str(collector)]}
            self.assertEqual(resolve_observer(plist, home, user),
                             (python, collector.parent.parent))
            for change in ({"UserName": "wrong"}, {"Label": "wrong"},
                           {"ProgramArguments": [str(python), "-m", "collector"]},
                           {"ProgramArguments": [str(python), "-c", str(collector)]},
                           {"Program": "/bin/sh"}):
                with self.assertRaises(ValueError):
                    resolve_observer({**plist, **change}, home, user)

    def test_running_process_required(self):
        self.assertEqual(running_pid("header\n\tstate = running\n\tpid = 123\n"), 123)
        for source in ("\tstate = waiting\n\tpid = 123\n",
                       "\tstate = running\n",
                       "\tstate = running\n\tpid = 1\n\tpid = 2\n"):
            with self.assertRaises(ValueError):
                running_pid(source)
