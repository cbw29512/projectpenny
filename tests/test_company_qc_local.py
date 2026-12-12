"""Offline checks for the corrected local-forward direction and bundle."""
from io import BytesIO
from pathlib import Path
import sys
import re
import subprocess
import unittest
from zipfile import ZipFile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from company_local_forward import command
from qualify_company_qc_local import local_bundle,QC_PORT
from company_qc_live import resident_config
from penny.qc.semantic_response import parse_observation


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

    def test_provisioning_public_key_parsers_execute(self):
        root=Path(__file__).resolve().parents[1]
        script=(root/"scripts/provision_company_qc_link.sh").read_text()
        # bash -n cannot check the awk programs or remote heredoc body.
        remote=script.split("<<'MAC'\n",1)[1].split("\nMAC\n",1)[0]
        subprocess.run(["bash","-n"],input=remote,text=True,check=True)
        programs=re.findall(r"awk '([^']+)'",script)
        self.assertEqual(len(programs),3)
        sample="ssh-ed25519 AAAAFixtureOnly comment\n"
        for program in programs:
            with self.subTest(program=program):
                result=subprocess.run(["awk",program],input=sample,text=True,
                                      capture_output=True,check=True)
                self.assertEqual(result.stdout,"ssh-ed25519 AAAAFixtureOnly\n")

    def test_live_model_selection_requires_exact_single_resident(self):
        row={"name":"qc-model","digest":"a"*64,"context_length":65536}
        def transport(path,**kwargs):
            self.assertEqual(path,"/api/ps")
            return {"models":[row]}
        cfg=resident_config("qc-model",transport=transport)
        self.assertEqual(cfg.context,65536)
        self.assertEqual(cfg.model_digest,"a"*64)
        with self.assertRaises(ValueError):
            resident_config("other",transport=transport)
        with self.assertRaises(ValueError):
            resident_config("qc-model",transport=lambda *a,**k:{"models":[row,row]})

    def test_semantic_rejection_reports_safe_specific_code(self):
        source = ["Export: downloads the current puzzle as a printable PDF."]
        cases = (
            ("not JSON", "invalid-json"),
            ('{"status":"satisfied"}', "invalid-field-set"),
            ('{"status":"approve","line":1,"quote":"x","reason":"r"}', "invalid-status"),
            ('{"status":"satisfied","line":1,"quote":"x","reason":null}', "invalid-quote-or-reason"),
            ('{"status":"blocked","line":1,"quote":"x","reason":"r"}', "blocked-claimed-proof"),
            ('{"status":"satisfied","line":"1","quote":"x","reason":"r"}', "invalid-line-number"),
            ('{"status":"satisfied","line":1,"quote":"private-mismatch","reason":"r"}',
             "nonexact-source-quote"),
        )
        for raw, code in cases:
            with self.subTest(code=code):
                with self.assertLogs("penny.qc.semantic_response",level="WARNING") as logs:
                    with self.assertRaises(ValueError):
                        parse_observation(raw,source)
                self.assertIn("code="+code,logs.output[0])
                self.assertNotIn("private-mismatch",logs.output[0])
                self.assertNotIn(source[0],logs.output[0])
