"""Offline negative controls for the actual browser service preflight."""
import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import unittest

from penny.qc.browser_containment import verify_containment

MODULE = "penny.qc.browser_containment"


class BrowserContainmentTests(unittest.TestCase):
    def setUp(self):
        self.status = "NoNewPrivs: 1\nCapEff: 00000000\nCapBnd: 00000000\n"
        self.net = "net:[22]"
        self.interfaces = [(1, "lo")]
        self.readonly = True
        self.visible = [Path("/home/penny-browser-link")]
        self.exposed = set()
        self.host_objects = set()
        self.service_data = [Path("/var/lib/penny-browser-link")]
        self.writable = True

    def check(self):
        def access(path, mode):
            if mode == os.W_OK | os.X_OK:
                return self.writable
            return path in self.exposed
        with patch(MODULE+".Path.read_text", return_value=self.status), \
             patch(MODULE+".os.readlink", return_value=self.net), \
             patch(MODULE+".socket.if_nameindex", return_value=self.interfaces), \
             patch(MODULE+".os.statvfs", return_value=SimpleNamespace(
                 f_flag=os.ST_RDONLY if self.readonly else 0)), \
             patch(MODULE+".os.path.exists", return_value=True), \
             patch(MODULE+".os.access", side_effect=access), \
             patch(MODULE+".os.path.lexists", side_effect=lambda p: p in self.host_objects), \
             patch(MODULE+".Path.iterdir", autospec=True, side_effect=lambda p: iter(
                 self.service_data if str(p)=="/var/lib" else self.visible)):
            return verify_containment({"host_netns": "net:[11]"})

    def test_expected_boundary(self):
        self.assertIs(self.check(), True)

    def test_each_missing_boundary_refused(self):
        for field, bad in (
                ("status", "NoNewPrivs: 0\nCapEff: 0\nCapBnd: 0"),
                ("status", "NoNewPrivs: 1\nCapEff: 1\nCapBnd: 0"),
                ("status", "NoNewPrivs: 1\nCapEff: 0\nCapBnd: 1"),
                ("net", "net:[11]"),
                ("interfaces", [(1, "lo"), (2, "eth0")]),
                ("readonly", False),
                ("visible", [Path("/home/penny-browser-link"), Path("/home/other")]),
                ("exposed", {"/srv"}),
                ("host_objects", {"/run/dbus/system_bus_socket"}),
                ("host_objects", {"/run/docker.sock"}),
                ("host_objects", {"/dev/nvidia0"}),
                ("service_data", [Path("/var/lib/penny-browser-link"), Path("/var/lib/other")]),
                ("writable", False)):
            with self.subTest(field=field, bad=bad):
                original = getattr(self, field)
                try:
                    setattr(self, field, bad)
                    with self.assertRaises(ValueError):
                        self.check()
                finally:
                    setattr(self, field, original)
