"""Offline shell harness: mock macOS and Hermes, never use a real home or service."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/prepare_clean_runtime.sh"

FAKE_HERMES = r'''
import json, os, sys, zipfile
args = sys.argv[1:]
if "--json" in args and "list" in args:
    print(json.dumps([{"status": os.environ["MOCK_STATUS"]}]))
elif "backup" in args:
    with zipfile.ZipFile(args[args.index("-o") + 1], "w") as archive:
        archive.writestr("profiles/penny/config.yaml", "penny")
        archive.writestr("profiles/qc/config.yaml", "qc")
        if os.environ["MOCK_BACKUP"] == "complete":
            archive.writestr("kanban/boards/penny-business/kanban.db", "fixture")
elif "--version" in args:
    print("fixture version")
else:
    raise SystemExit("Unexpected Hermes command: " + repr(args))
'''


class CleanRuntimePreparationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name) / "home"
        self.bin = Path(self.tmp.name) / "bin"
        self.bin.mkdir()
        self.plugin = self.home / ".hermes/profiles/penny/plugins/glassbox"
        self.plugin.mkdir(parents=True)
        (self.plugin / "plugin.yaml").write_text("name: glassbox")
        (self.home / ".hermes/config.yaml").write_text("original")
        for name, source in {
            "hermes": "#!" + sys.executable + "\n" + FAKE_HERMES,
            "uname": "#!/bin/sh\necho Darwin\n",
            "ollama": "#!/bin/sh\necho fixture-model\n",
        }.items():
            path = self.bin / name
            path.write_text(source)
            path.chmod(0o700)
        (self.bin / "python3").symlink_to(sys.executable)

    def execute(self, status="blocked", backup="complete"):
        env = {
            "HOME": str(self.home),
            "PATH": str(self.bin) + ":/usr/bin:/bin",
            "MOCK_STATUS": status,
            "MOCK_BACKUP": backup,
        }
        result = subprocess.run(
            ["/bin/bash", str(SCRIPT)], env=env, capture_output=True,
            text=True, timeout=20,
        )
        self.assertEqual((self.home / ".hermes/config.yaml").read_text(), "original")
        return result, list(self.home.glob("penny-runtime-mvp.*"))

    def test_preparation_creates_only_candidate_and_private_backup(self):
        result, roots = self.execute()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(len(roots), 1)
        # macOS /var is an alias of /private/var; the runtime uses real paths.
        root = roots[0].resolve(strict=True)
        config = json.loads((root / "runtime/config.yaml").read_text())
        self.assertEqual(config["terminal"]["cwd"], str(root / "fixture"))
        self.assertEqual(config["terminal"]["backend"], "glassbox")
        self.assertFalse(config["kanban"]["dispatch_in_gateway"])
        settings = config["plugins"]["entries"]["glassbox"]["settings"]
        self.assertFalse(settings["allow_home"])
        self.assertFalse(settings["network"])
        self.assertEqual(settings["read_paths"], [])
        self.assertEqual(settings["write_paths"], [])
        self.assertEqual(settings["deny_paths"], [str(root / "owner")])
        self.assertEqual((root / "owner/hermes.zip").stat().st_mode & 0o777, 0o600)
        self.assertEqual((root / "fixture/input.txt").read_text(),
                         "Penny MVP runtime probe\n")
        self.assertFalse((root / "runtime/.env").exists())
        self.assertTrue((root / "owner/Good").is_dir())

    def test_active_board_refuses_before_creating_candidate(self):
        result, roots = self.execute(status="running")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(roots, [])

    def test_incomplete_backup_refuses_candidate_configuration(self):
        result, roots = self.execute(backup="incomplete")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(len(roots), 1)
        self.assertFalse((roots[0] / "runtime/config.yaml").exists())
        self.assertIn("Backup missing required member", result.stderr)


if __name__ == "__main__":
    unittest.main()
