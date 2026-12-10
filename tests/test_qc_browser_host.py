"""Verify positive/negative discrimination and safe fixed browser invocation."""
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import Mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from qualify_browser_host import probe,result_matches


class BrowserHostTests(unittest.TestCase):
    def test_exact_dom_output(self):
        self.assertTrue(result_matches(b'<output id="result">780</output>',"780"))
        self.assertFalse(result_matches(b'<script>780</script><output id="result">779</output>',"780"))
        self.assertFalse(result_matches(b'<output id="result">780</output><output id="result">780</output>',"780"))

    def test_good_and_bad_fixture(self):
        run=Mock(side_effect=[
            subprocess.CompletedProcess([],0,b'<output id="result">780</output>',b''),
            subprocess.CompletedProcess([],0,b'<output id="result">779</output>',b'')])
        rows=probe("/snap/bin/chromium",Path("/private/test-profile"),run=run)
        self.assertEqual([r["case"] for r in rows],["known_good","seeded_bad"])
        for call in run.call_args_list:
            argv=call.args[0]
            self.assertNotIn("--no-sandbox",argv)
            self.assertIn("--user-data-dir=/private/test-profile",argv)
            self.assertTrue(argv[-1].startswith("data:text/html;"))
            self.assertEqual(call.kwargs["timeout"],45)
        self.assertNotEqual(run.call_args_list[0].args[0][-1],run.call_args_list[1].args[0][-1])

    def test_fails_closed_when_defect_not_detected(self):
        run=Mock(return_value=subprocess.CompletedProcess([],0,b'<output id="result">780</output>',b''))
        with self.assertRaises(ValueError):
            probe("/snap/bin/chromium",Path("/private/test-profile"),run=run)
