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
        self.assertEqual(config.context,65536)
        self.assertIs(config.think,False)
        self.assertEqual(config.max_prompt_bytes,20000)
        self.assertEqual(config.max_output_tokens,4096)
        self.assertEqual(config.model,"penny-research:9b-64k")
        self.assertEqual(config.model_digest,
            "0030bfd1336538115cf8b137f77de7c11dab36974ec47ebe4638e12ab322b3db")
        self.assertEqual(parse_allowlist(json.loads((ROOT/"sources.json").read_text())),
                         frozenset({("qualification","https://example.org/")}))
