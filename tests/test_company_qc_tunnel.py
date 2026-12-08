"""Real loopback fixture and exact remote bundle test; no SSH in CI."""
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import sys
import json
import subprocess
from threading import Thread
import unittest
from zipfile import ZipFile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from company_qc_tunnel_fixture import build_server, inspect_client
from qualify_company_qc_tunnel import bundle_bytes, BOOTSTRAP
from company_tunnel_diagnostics import failure_code


class TunnelFixtureTests(unittest.TestCase):
    def test_real_proxy_and_client(self):
        token,artifact = "a"*64,b"synthetic fixture"
        server,calls = build_server(token,artifact)
        thread = Thread(target=server.serve_forever,kwargs={"poll_interval":0.05})
        thread.start()
        try:
            row = inspect_client(server.server_address[1],token,artifact)
            self.assertEqual(row["artifact_sha256"],sha256(artifact).hexdigest())
            self.assertIs(row["unauthorized_rejected"],True)
            self.assertIs(row["production_authorized"],False)
            self.assertEqual(calls,["/api/chat"])
        finally:
            server.shutdown()
            server.server_close()
            thread.join(2)

    def test_bundle_uses_exact_existing_qc_client(self):
        raw = bundle_bytes(54321,"a"*64,b"synthetic")
        root = Path(__file__).resolve().parents[1]
        with ZipFile(BytesIO(raw)) as z:
            self.assertEqual(z.read("penny/qc/remote_client.py"),
                             (root/"penny/qc/remote_client.py").read_bytes())
            self.assertIn("fixture.json",z.namelist())
            self.assertNotIn("penny/runtime/native_decision.py",z.namelist())

    def test_transferred_bundle_executes_in_isolated_interpreter(self):
        token,artifact = "a"*64,b"synthetic isolated fixture"
        server,calls = build_server(token,artifact)
        thread = Thread(target=server.serve_forever,kwargs={"poll_interval":0.05})
        thread.start()
        try:
            payload = bundle_bytes(server.server_address[1],token,artifact)
            # CI is Linux. Relax only the target OS assertion for this test;
            # retain the actual bootstrap, zip imports and HTTP client.
            bootstrap = BOOTSTRAP.replace("sys.platform != 'darwin' or ", "", 1)
            run = subprocess.run([sys.executable,"-I","-B","-c",bootstrap],
                                 input=payload,capture_output=True,timeout=15)
            self.assertEqual(run.returncode,0,run.stderr.decode("utf-8"))
            self.assertEqual(json.loads(run.stdout)["artifact_sha256"],
                             sha256(artifact).hexdigest())
            self.assertEqual(calls,["/api/chat"])
        finally:
            server.shutdown()
            server.server_close()
            thread.join(2)

    def test_remote_failure_categories(self):
        for raw,expected in (
            (b"ModuleNotFoundError: No module named 'penny.qc.request'", "bundle-import-failed"),
            (b"Error: remote port forwarding failed for listen port", "remote-forward-refused"),
            (b"zsh: no such file or directory: /private/path", "remote-python-missing"),
            (b"ConnectionRefusedError: connection refused", "remote-connection-refused"),
            (b"Permission denied (publickey)", "ssh-authentication-failed"),
            (b"unclassified remote text", "remote-execution-failed")):
            with self.subTest(expected=expected):
                self.assertEqual(failure_code(1,raw),expected)
