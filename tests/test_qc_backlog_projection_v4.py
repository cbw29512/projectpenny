"""Preserve v4 native receipts and memory while classifying expanded backlog."""
import ast
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
from patch_active_queue_admission import patch_python
from patch_active_card_evidence import patch_evidence
from patch_active_mac_memory import patch_card
from extend_active_backlog import extend
from owner_backlog_specs import KEYS


class BacklogProjectionV4Tests(unittest.TestCase):
    def test_existing_v4_remote_payload_and_idempotency(self):
        s=ROOT/"scripts"
        v2=patch_python((s/"active_company_cards.py").read_text())
        v3=patch_evidence(v2,(s/"active_card_evidence.py").read_text())
        v4=patch_card(v3,(s/"mac_memory_telemetry.py").read_text())
        result=extend(v4)
        self.assertEqual(extend(result),result)
        node=next(n for n in ast.parse(result).body if isinstance(n,ast.Assign)
            and any(isinstance(t,ast.Name) and t.id=="REMOTE" for t in n.targets))
        body=ast.literal_eval(node.value)
        self.assertIn("penny-native-cards/v4",body)
        self.assertIn("mac_memory=mac_memory",body)
        self.assertIn("card_evidence(conn,card",body)
        self.assertIn("idempotency_key FROM tasks",body)
        self.assertIn(repr(KEYS),body)
        self.assertIn("admission(tid,status,key)",body)
        compile(body,"remote","exec")
