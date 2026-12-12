"""Offline deployment contract checks; no actual account or SSH mutations."""
import json
import os
from pathlib import Path
import subprocess
import unittest

from penny.qc.adapter_config import AdapterConfig
from penny.runtime.research_capture import parse_allowlist
from penny.runtime.research_ssh import USER, COMMAND

ROOT = Path(__file__).resolve().parents[1]/"deployment"/"research"


class ResearchDeploymentTests(unittest.TestCase):
    def test_exact_restricted_account_rules(self):
        lines = [line.strip() for line in (ROOT/"penny-research-link.conf").read_text().splitlines()
                 if line.strip() and not line.startswith("#")]
        self.assertEqual(lines[0], "Match User "+USER)
        self.assertEqual(lines[-1], "Match all")
        self.assertEqual(set(lines[1:-1]), {
            "AuthenticationMethods publickey", "PubkeyAuthentication yes",
            "PasswordAuthentication no", "KbdInteractiveAuthentication no",
            "AuthorizedKeysFile /etc/ssh/penny-research-link.authorized_keys",
            "ForceCommand /opt/penny-research-link/run-research", "DisableForwarding yes",
            "AllowTcpForwarding no", "AllowStreamLocalForwarding no",
            "AllowAgentForwarding no", "X11Forwarding no", "PermitTTY no",
            "PermitTunnel no", "PermitUserRC no", "MaxSessions 1"})

    def test_wrapper_rejects_shell_and_extra_arguments(self):
        for supplied in ("", "id", "sh", COMMAND+" extra", COMMAND+"; id"):
            with self.subTest(command=supplied):
                result = subprocess.run(["/bin/sh", str(ROOT/"run-research")],
                    env=dict(os.environ, SSH_ORIGINAL_COMMAND=supplied),
                    input=b"", capture_output=True, timeout=3)
                self.assertEqual(result.returncode,126)
                self.assertEqual(result.stdout,b"")

    def test_qualification_config_and_scope(self):
        config=AdapterConfig(**json.loads((ROOT/"model.json").read_text()))
        self.assertEqual(config,AdapterConfig(**json.loads((ROOT/"candidate-gpt-oss-20b.json").read_text())))
        self.assertEqual(config.context,65536)
        self.assertEqual(config.think,"low")
        self.assertEqual(config.max_prompt_bytes,20000)
        self.assertEqual(config.max_output_tokens,4096)
        self.assertEqual(config.model,"gpt-oss:20b")
        self.assertEqual(config.model_digest,
            "f38aa0c53da5f8c49d08c43a99df24ff53167fe68e24664a7777288e7656fdfe")
        self.assertEqual(parse_allowlist(json.loads((ROOT/"sources.json").read_text())),
                         frozenset({("qualification","https://example.org/")}))
