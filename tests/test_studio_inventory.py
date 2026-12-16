import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import patch

from penny_originals import studio_inventory as inventory
from penny_originals import studio_probe as probe


class ServiceHandler(BaseHTTPRequestHandler):
    seen = []

    def do_GET(self):
        self.seen.append(self.path)
        if self.path == "/redirect":
            self.send_response(302)
            self.send_header("Location", "http://192.0.2.1/")
            self.end_headers()
            return
        data = {
            "/system_stats": {"system": {"ram_total": 64, "secret": "not exposed"},
                              "devices": [{"name": "MPS", "type": "mps", "vram_total": 32}]},
            "/prompt": {"exec_info": {"queue_remaining": 2}, "prompt": "not exposed"},
            "/api/tags": {"models": [{"name": "local", "size": 2, "secret": "not exposed"}]},
            "/api/ps": {"models": [{"name": "local", "size_vram": 4}]},
        }.get(self.path)
        if self.path.startswith("/models/"):
            data = ["ltx-test.safetensors"]
        if data is None:
            self.send_error(404)
            return
        raw = json.dumps(data).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, *args):
        pass


class StudioProbeTests(unittest.TestCase):
    def setUp(self):
        ServiceHandler.seen.clear()
        self.server = HTTPServer(("127.0.0.1", 0), ServiceHandler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.port = self.server.server_address[1]
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.thread.join, 5)
        self.addCleanup(self.server.shutdown)

    def test_get_only_and_filtered_comfy_evidence(self):
        data = probe.comfyui(self.port)
        self.assertEqual(data["queue"]["value"]["queue_remaining"], 2)
        self.assertEqual(data["system"]["value"]["devices"][0]["type"], "mps")
        self.assertNotIn("not exposed", json.dumps(data))
        self.assertIn("ltx-test.safetensors", data["models"]["checkpoints"]["value"]["files"])
        self.assertTrue(all(path == "/system_stats" or path == "/prompt" or
                            path.startswith("/models/") for path in ServiceHandler.seen))

    def test_ollama_installed_and_loaded_separately(self):
        data = probe.ollama(self.port)
        self.assertEqual(data["loaded_models"]["value"]["models"][0]["size_vram"], 4)
        self.assertEqual(data["installed_models"]["value"]["models"][0]["size"], 2)
        self.assertNotIn("secret", json.dumps(data))

    def test_redirect_is_not_followed(self):
        self.assertEqual(probe.get_local(self.port, "/redirect")["http_status"], 302)
        self.assertEqual(ServiceHandler.seen, ["/redirect"])

    def test_invalid_shape_is_not_claimed_as_observed(self):
        with patch.object(probe, "get_local", return_value={"status": "observed", "value": []}):
            result = probe.comfyui()
            self.assertEqual(result["system"]["status"], "unavailable")
            self.assertEqual(result["queue"]["status"], "not_checked")

    def test_unavailable_is_not_missing(self):
        with patch.object(probe, "get_local", return_value={"status": "unavailable"}):
            self.assertEqual(probe.ollama()["loaded_models"]["status"], "unavailable")
            self.assertEqual(probe.comfyui()["queue"]["status"], "not_checked")


class StudioInventoryTests(unittest.TestCase):
    def test_environment_inspected_without_imports(self):
        with tempfile.TemporaryDirectory() as temp:
            env = Path(temp)
            (env / "bin").mkdir()
            (env / "bin/python").touch()
            site = env / "lib/python3.12/site-packages"
            site.mkdir(parents=True)
            (site / "pillow-13.0.0.dist-info").mkdir()
            (site / "something_else-1.0.dist-info").mkdir()
            data = inventory._packages(env, {"pillow"})
            self.assertEqual(data["packages"], {"pillow": "13.0.0"})
            self.assertEqual(data["status"], "present_not_tested")

    def test_processes_sorted_and_paths_reduced_to_names(self):
        with patch.object(inventory, "command", return_value={
                "status": "observed", "value": "5 10 /bin/a\n6 500 /private/path/ollama\n"}):
            records = inventory._processes()["value"]
            self.assertEqual(records[0], {"pid": 6, "rss_kib": 500, "executable": "ollama"})
            self.assertNotIn("/private/path", json.dumps(records))

    def test_collect_never_starts_installed_tools(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(inventory, "ollama", return_value={}), \
                patch.object(inventory, "comfyui", return_value={}), \
                patch.object(inventory, "command", return_value={"status": "unavailable"}) as cmd, \
                patch.object(inventory.platform, "system", return_value="Darwin"):
            report = inventory.collect(Path(temp))
            self.assertEqual(report["schema"], inventory.SCHEMA)
            self.assertEqual(set(report["memory"]), {"physical_bytes", "swap_usage", "vm_stat", "top_processes"})
            self.assertEqual({call.args[0][0] for call in cmd.call_args_list},
                             {"/usr/sbin/sysctl", "/usr/bin/vm_stat", "/bin/ps"})
