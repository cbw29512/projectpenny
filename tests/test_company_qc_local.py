"""Offline checks for the corrected local-forward direction and bundle."""
from io import BytesIO
from pathlib import Path
import sys
import unittest
from zipfile import ZipFile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from company_local_forward import command
from qualify_company_qc_local import local_bundle,QC_PORT


class LocalForwardTests(unittest.TestCase):
    def test_no_reverse_forward_or_shell(self):
        cmd=command("192.168.50.50","penny-qc-link","/tmp/key","/tmp/known",54321,QC_PORT)
        self.assertIn("-NT",cmd)
        self.assertNotIn("-R",cmd)
        self.assertEqual(cmd[cmd.index("-L")+1],"127.0.0.1:54321:127.0.0.1:18883")
        self.assertIn("StrictHostKeyChecking=yes",cmd)
        self.assertIn("IdentityAgent=none",cmd)
        self.assertEqual(cmd[-1],"penny-qc-link@192.168.50.50")

    def test_bundle_contains_existing_client_and_forwarder(self):
        cfg={"token":"a"*64,"artifact":"synthetic","qc_port":QC_PORT,
             "host":"192.168.50.50","user":"penny-qc-link","key":"/tmp/key","known":"/tmp/known"}
        with ZipFile(BytesIO(local_bundle(cfg))) as z:
            self.assertIn("company_local_forward.py",z.namelist())
            self.assertIn("penny/qc/request.py",z.namelist())
            self.assertIn("penny/qc/result.py",z.namelist())
            self.assertIn("local.json",z.namelist())

    def test_policy_has_no_general_shell_or_reverse_forward(self):
        path=Path(__file__).resolve().parents[1]/"deployment/qc/penny-qc-link.conf"
        policy=path.read_text()
        for line in ("Match User penny-qc-link","AllowTcpForwarding local",
                     "PermitOpen 127.0.0.1:18883","PermitListen none","MaxSessions 0",
                     "AuthenticationMethods publickey","PasswordAuthentication no"):
            self.assertIn(line,policy)
