"""Check exact v4 projection, source ordering and live queue renderer."""
import ast
from pathlib import Path
import subprocess
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
S=ROOT/"scripts"
sys.path.insert(0,str(S))
from live_backlog_screen import card_source, floor_source, live_floor
from patch_active_queue_admission import patch_python
from patch_active_card_evidence import patch_evidence
from patch_active_mac_memory import patch_card


class LiveBacklogTests(unittest.TestCase):
    def test_v4_native_source(self):
        v2=patch_python((S/"active_company_cards.py").read_text())
        v3=patch_evidence(v2,(S/"active_card_evidence.py").read_text())
        v4=patch_card(v3,(S/"mac_memory_telemetry.py").read_text())
        desired=card_source(v4)
        node=next(n for n in ast.parse(desired).body if isinstance(n,ast.Assign)
            and any(isinstance(t,ast.Name) and t.id=="REMOTE" for t in n.targets))
        remote=ast.literal_eval(node.value)
        self.assertIn("ORDER BY priority DESC,title,id LIMIT 201",remote)
        self.assertIn("penny-native-cards/v4",remote)
        self.assertIn("mac_memory=mac_memory",remote)
        self.assertIn("card_evidence(conn,card",remote)
        self.assertIn("tick-_last_attempt>=5",desired)
        self.assertIn("PRAGMA query_only=ON",remote)

    def test_full_queue_renderer(self):
        js=live_floor(floor_source())
        subprocess.run(["node","--check"],input=js,text=True,check=True,timeout=15)
        # Invoke the test file directly so stdin reaches the actual VM fixture,
        # rather than depending on the Node test-runner child stdin behavior.
        subprocess.run(["node",str(ROOT/"tests/live-backlog-screen.test.mjs")],
            input=js,text=True,check=True,timeout=20)
