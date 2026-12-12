"""Slim screen source and projection regressions; never touches a real dashboard."""
from pathlib import Path
import subprocess
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
from slim_active_company_screen import transform
from patch_active_card_evidence import patch_evidence, patch_lanes
from patch_active_queue_admission import patch_python, patch_js
from slim_renderer_switch import replace_renderer


class SlimScreenTests(unittest.TestCase):
    def test_exact_legacy_renderer_replacement(self):
        legacy=(ROOT/"scripts/active_company_review.js").read_text()
        slim=(ROOT/"scripts/slim_active_company_screen.js").read_text()
        old=legacy.replace("function renderCompanyMetrics(m){",
            "function renderCompanyMetrics(m){\n  renderPennyCards(m?.production_cards);")
        html="MACBOOK AI <span>PRODUCTION</span> NUCBOX <span>RESEARCH &amp; QC</span> OWNER ATTENTION"
        js=old+"\nfunction render(){metric('NAS CLIPS',7);metric('VRAM','13/16');}"
        files,hidden=transform(html,js,"",legacy=legacy,slim=slim)
        self.assertEqual(hidden,["NAS CLIPS"])
        self.assertIn("pennyOpsHiddenMetric('NAS CLIPS',7)",files["web/app.js"])
        self.assertIn("metric('VRAM','13/16')",files["web/app.js"])
        self.assertIn("PENNY &amp; QC",files["web/index.html"])
        # The old renderer remains inert for source compatibility; the
        # callable replacement contains no historical examination panel.
        self.assertIn("function pennyOpsRetiredRenderCompanyMetrics(",files["web/app.js"])
        self.assertEqual(files["web/app.js"].count("function renderCompanyMetrics("),1)
        self.assertNotIn("HISTORICAL EXAM",slim)
        subprocess.run(["node","--check"],input=files["web/app.js"],text=True,check=True)
        with self.assertRaises(ValueError):
            transform(html,"unknown renderer","",legacy=legacy,slim=slim)

    def test_projection_uses_fresh_native_state_and_correct_model(self):
        subprocess.run(["node","--test",str(ROOT/"tests/slim-active-screen.test.mjs")],
                       check=True,timeout=20)

    def test_upgrade_real_existing_v2_source(self):
        source=patch_python((ROOT/"scripts/active_company_cards.py").read_text())
        upgraded=patch_evidence(source,(ROOT/"scripts/active_card_evidence.py").read_text())
        ns={"__name__":"fixture"}
        exec(upgraded,ns)
        self.assertIn("penny-native-cards/v3",ns["REMOTE"])
        row={"schema":"penny-native-cards/v3","sampled_at":100,
             "cards":[{"id":"one","title":"One","status":"done","assignee":"qc",
                       "admission":"not_applicable","receipt":"pass","input_requested":False}]}
        self.assertIsNotNone(ns["validate"](row,100))
        row["cards"][0]["status"]="running"
        self.assertIsNone(ns["validate"](row,100))
        js=patch_lanes(patch_js((ROOT/"scripts/active_company_cards.js").read_text()))
        subprocess.run(["node","--check"],input=js,text=True,check=True)
        self.assertIn("row.receipt==='pass')lane='pass'",js)

    def test_local_extensions_do_not_prevent_renderer_switch(self):
        legacy=(ROOT/"scripts/active_company_review.js").read_text()
        slim=(ROOT/"scripts/slim_active_company_screen.js").read_text()
        # Reproduce the observed field failure: installed function body is
        # no longer the byte-exact repository template.
        edited=legacy.replace("  const target=el('company-measurements');",
            "  // Owner-added display extension\n  const target=el('company-measurements');")
        floor=(ROOT/"scripts/active_company_cards.js").read_text().replace(
            "  fragment.append(title);",
            "  fragment.append(title);\n  fragment.append(make('div','','PENNY WORKING ON:'));")
        source=floor+"\n"+edited+"\nfunction render(){renderCompanyMetrics({});}"
        html="<h2>MACBOOK AI <small>PRODUCTION</small></h2><h2>NUCBOX <small>RESEARCH &amp; QC</small></h2>"
        files,_=transform(html,source,"",legacy=legacy,slim=slim)
        fresh=patch_lanes(patch_js((ROOT/"scripts/active_company_cards.js").read_text()))
        upgraded=replace_renderer(files["web/app.js"],"renderPennyCards",fresh)
        self.assertEqual(upgraded.count("function renderPennyCards("),1)
        self.assertEqual(upgraded.count("function renderCompanyMetrics("),1)
        self.assertIn("function pennyOpsRetiredRenderPennyCards(",upgraded)
        self.assertIn("Owner-added display extension",upgraded)
        self.assertIn("function render(){renderCompanyMetrics({});}",upgraded)
        self.assertIn("PENNY &amp; QC",files["web/index.html"])
        self.assertNotIn("RESEARCH &amp; QC",files["web/index.html"])
        subprocess.run(["node","--check"],input=upgraded,text=True,check=True)
        with self.assertRaises(ValueError):
            replace_renderer(source+floor,"renderPennyCards",fresh)
