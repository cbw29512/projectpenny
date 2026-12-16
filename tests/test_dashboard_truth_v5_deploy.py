"""Test v5 source guard and deployment decisions without live IO."""
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"scripts"))
from stage_owner_dashboard_truth_v5 import upgrade_v5_js, stage
from deploy_owner_dashboard_truth_v5 import deploy, garden_run, GARDEN
from test_dashboard_truth_v5_reader import SOURCE
from patch_active_queue_admission import patch_js
from patch_active_card_evidence import patch_lanes

SCRIPTS = ROOT/"scripts"
RENDERER = (SCRIPTS/"owner_dashboard_truth_v5.js").read_text()
floor = patch_lanes(patch_js((SCRIPTS/"active_company_cards.js").read_text()))
metrics = (SCRIPTS/"slim_active_company_screen.js").read_text()
fixture = (floor + "\n" + metrics).replace("penny-native-cards/v3","penny-native-cards/v4")
fixture = fixture.replace("  pennyOpsHideBusiness();",
    "  pennyRenderMacMemory(view.feed?.mac_memory,Math.floor(Date.now()/1000));\n  pennyOpsHideBusiness();")
fixture += "\nfunction pennyRenderMacMemory(row,now){ return row; }\nfunction unrelated(){return 42;}\n"
RUN = {"id":7,"ended_at":80,"outcome":"timed_out","source":"outcome"}
FEED = {"schema":"penny-native-cards/v5","sampled_at":100,
        "cards":[{"id":GARDEN,"last_run":RUN}],"mac_memory":{"sampled_at":99}}


class V5DeploymentTests(unittest.TestCase):
    def test_retain_memory_fetch_loop_and_old_code(self):
        new=upgrade_v5_js(fixture,RENDERER)
        self.assertIn("function pennyRenderMacMemory(row,now){ return row; }",new)
        self.assertIn("function unrelated(){return 42;}",new)
        self.assertIn("pennyRenderMacMemory(feed?.mac_memory,now)",new)
        self.assertEqual(new.count("function renderPennyCards("),1)
        self.assertEqual(new.count("function renderCompanyMetrics("),1)
        subprocess.run(["node","--check"],input=new,text=True,check=True)
        with self.assertRaises(ValueError):
            upgrade_v5_js(new,RENDERER)

    def test_stage_both_files_without_changing_live(self):
        with TemporaryDirectory() as tmp:
            base=Path(tmp)
            root=base/"live"
            (root/"studio").mkdir(parents=True)
            (root/"web").mkdir()
            work=base/"work"
            work.mkdir()
            (root/"studio/active_company_cards.py").write_text(SOURCE)
            (root/"web/app.js").write_text(fixture)
            self.assertEqual(len(stage(root,work)),2)
            self.assertEqual((root/"web/app.js").read_text(),fixture)
            self.assertEqual((root/"studio/active_company_cards.py").read_text(),SOURCE)
            self.assertIn("penny-native-cards/v5",(work/"stage/web/app.js").read_text())

    def test_live_gate_requires_native_garden_outcome_and_memory(self):
        self.assertEqual(garden_run(FEED,memory_required=True),RUN)
        for row in ({**FEED,"cards":[]},{**FEED,"mac_memory":None},
                    {**FEED,"cards":[{"id":GARDEN,"last_run":{**RUN,"outcome":"unknown"}}]}):
            with self.assertRaises(ValueError):
                garden_run(row,memory_required=True)

    def test_failed_preflight_never_installs_or_restarts(self):
        import deploy_owner_dashboard_truth_v5 as mod
        with patch.object(mod,"command",return_value="active") as command, \
             patch.object(mod,"feed",return_value={"schema":"penny-native-cards/v4","sampled_at":100,"mac_memory":None}), \
             patch.object(mod.time,"time",return_value=100), \
             patch.object(mod,"stage",return_value={}), \
             patch.object(mod,"load_reader") as reader, \
             patch.object(mod,"install") as install:
            reader.return_value.validate.return_value=None
            with self.assertRaises(ValueError):
                deploy(Path("/unused"),Path("/unused2"),apply=True)
            install.assert_not_called()
            command.assert_called_once_with("systemctl","--user","is-active","penny-command-center.service")



    def test_failed_live_acceptance_rolls_back_only_dashboard(self):
        import deploy_owner_dashboard_truth_v5 as mod
        with patch.object(mod,"command",side_effect=["active","",""]) as command, \
             patch.object(mod,"feed",side_effect=[
                 {"schema":"penny-native-cards/v4","sampled_at":100,"mac_memory":None},
                 None,
             ]), patch.object(mod.time,"time",return_value=100), \
             patch.object(mod.time,"monotonic",side_effect=[0,0,61]), \
             patch.object(mod.time,"sleep"), patch.object(mod,"stage",return_value={"files":"hash"}), \
             patch.object(mod,"load_reader") as reader, \
             patch.object(mod,"install") as install, patch.object(mod,"restore") as restore:
            reader.return_value.validate.side_effect=[FEED,None]
            with self.assertRaises(RuntimeError):
                deploy(Path("/unused"),Path("/unused2"),apply=True)
            install.assert_called_once()
            restore.assert_called_once_with(Path("/unused"),Path("/unused2"))
            self.assertEqual(command.call_args_list[-1].args,
                             ("systemctl","--user","restart","penny-command-center.service"))

if __name__=="__main__":
    unittest.main()
