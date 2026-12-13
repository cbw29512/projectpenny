"""Presentation-only regression checks against observed Operations source anchors."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from consolidate_active_company_screen import consolidate

HTML='<main><div class="lanes" id="mac-lanes"></div><div id="mac-strip"></div><div class="lanes" id="nuc-lanes"></div><div id="nuc-strip"></div><section id="penny-flex-floor"></section><section id="company-measurements"></section><div id="business"></div><div id="alerts"></div></main><footer id="services"></footer>'
JS="""function render(){
  el('header-stats').replaceChildren(metric('REVENUE','—'),metric('VERIFIED PRODUCTS','—'),metric('MAC UPTIME',dur(mac.host?.uptime)),metric('NUC UPTIME',dur(nuc.host?.uptime)));
  lanes('mac',mac);lanes('nuc',nuc);host('mac',mac.host);
  a.append(metric('PENNY TOK/S','—'),metric('GPU LOAD','—'),metric('MEM PRESSURE','—'));
  const business=[...d.mentorship.boards['penny-business']];rotate(el('business'),business,'Unknown',4,false);
  renderCompanyMetrics(d?.company_metrics);
  const services=o.services??{};
}"""


class ConsolidationTests(unittest.TestCase):
    def test_one_production_floor_preserves_other_telemetry(self):
        result=consolidate(HTML,JS,"")
        html,js,css=(result[name] for name in ("web/index.html","web/app.js","web/style.css"))
        for key in ("mac-lanes","nuc-lanes"):
            self.assertNotIn(key,html)
        for key in ("mac-strip","nuc-strip","penny-flex-floor","company-measurements","alerts","services"):
            self.assertIn(key,html)
        self.assertNotIn("d.mentorship.boards['penny-business']",js)
        self.assertNotIn("lanes('mac',mac)",js)
        self.assertNotIn("PENNY TOK/S",js)
        self.assertNotIn("MAC UPTIME",js)
        self.assertIn("renderCompanyMetrics(d?.company_metrics)",js)
        self.assertIn("Mailbox receipts",js)
        self.assertIn("REVENUE",js)
        self.assertIn("minmax(0,1fr)",css)

    def test_unknown_predecessor_rejected(self):
        with self.assertRaises(ValueError):
            consolidate(HTML.replace("mac-lanes","foreign-lanes"),JS,"")


if __name__=="__main__":
    unittest.main()
