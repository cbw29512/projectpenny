"""MacBook memory reporting against the owner's observed native output."""
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import Mock

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
from mac_memory_telemetry import parse_memory_pressure, observe_mac_memory, validate_memory
from patch_active_mac_memory import patch_card, patch_display
from patch_active_queue_admission import patch_python,patch_js
from patch_active_card_evidence import patch_evidence,patch_lanes

SAMPLE="""The system has 68719476736 (4194304 pages with a page size of 16384).

Stats:
Pages free: 52717
Pages purgeable: 8610
Pages wired down: 2438163

Compressor Stats:
Pages used by compressor: 819442

System-wide memory free percentage: 21%
"""


class MacMemoryTests(unittest.TestCase):
    def test_observed_16k_page_counts(self):
        row=parse_memory_pressure(SAMPLE,100)
        self.assertEqual(row["total_bytes"],64*2**30)
        self.assertEqual(row["wired_bytes"],2438163*16384)
        self.assertEqual(row["compressed_bytes"],819442*16384)
        self.assertEqual(row["free_indicator_percent"],21)
        self.assertIsNone(validate_memory(row,146))
        self.assertIsNone(parse_memory_pressure(SAMPLE.replace("16384","4096"),100))
        self.assertIsNone(parse_memory_pressure(SAMPLE+"Pages wired down: 1\n",100))

    def test_read_only_command_and_failure(self):
        run=Mock(return_value=Mock(stdout=SAMPLE))
        self.assertIsNotNone(observe_mac_memory(run=run,clock=lambda:100))
        self.assertEqual(run.call_args.args[0],["/usr/bin/memory_pressure"])
        run.side_effect=subprocess.TimeoutExpired("memory_pressure",2)
        self.assertIsNone(observe_mac_memory(run=run,clock=lambda:100))

    def test_real_card_upgrade_preserves_task_when_memory_invalid(self):
        scripts=ROOT/"scripts"
        v2=patch_python((scripts/"active_company_cards.py").read_text())
        v3=patch_evidence(v2,(scripts/"active_card_evidence.py").read_text())
        v4=patch_card(v3,(scripts/"mac_memory_telemetry.py").read_text())
        ns={"__name__":"fixture"}
        exec(v4,ns)
        compile(ns["REMOTE"],"remote","exec")
        card={"id":"one","title":"One","status":"done","assignee":"qc",
              "admission":"not_applicable","receipt":"pass","input_requested":False}
        feed={"schema":"penny-native-cards/v4","sampled_at":100,"cards":[card],
              "mac_memory":parse_memory_pressure(SAMPLE,100)}
        self.assertEqual(ns["validate"](feed,100),feed)
        feed["mac_memory"]["free_indicator_percent"]=101
        result=ns["validate"](feed,100)
        self.assertIsNone(result["mac_memory"])
        self.assertEqual(result["cards"],[card])

    def test_frontend_upgrade_and_dom_regression(self):
        scripts=ROOT/"scripts"
        source=patch_lanes(patch_js((scripts/"active_company_cards.js").read_text()))
        source+=(scripts/"slim_active_company_screen.js").read_text()
        updated=patch_display(source,(scripts/"mac_memory_display.js").read_text())
        subprocess.run(["node","--check"],input=updated,text=True,check=True)
        subprocess.run(["node","--test",str(ROOT/"tests/mac-memory-display.test.mjs")],
                       check=True,timeout=20)
