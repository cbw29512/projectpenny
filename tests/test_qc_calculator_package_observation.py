"""Physical package diagnostic must bind both modes to identical HTML."""
from hashlib import sha256
import unittest
from unittest.mock import Mock

from penny.qc.calculator_package_observation import inspect_browser_package
from test_qc_browser_diagnostic_replay import pair


class CalculatorPackageObservationTests(unittest.TestCase):
    def test_both_modes_preserved_and_failure_not_erased(self):
        raw=b"existing HTML"
        revision="a"*40
        browser="Chrome/test"
        replies={}
        for mode,expected in (("functional","passed"),("layout","failed")):
            _,result=pair(mode,expected)
            replies[mode]={**result,"runtime_revision":revision,
                           "artifact_sha256":sha256(raw).hexdigest(),"browser":browser}
        runner=Mock(side_effect=lambda candidate,*,mode:replies[mode])
        persist=Mock()
        rows=inspect_browser_package(raw,runner=runner,revision=revision,
                                     browser=browser,persist=persist)
        self.assertEqual(rows["functional"]["status"],"passed")
        self.assertEqual(rows["layout"]["status"],"failed")
        self.assertEqual([call.args[0] for call in persist.call_args_list],
                         ["functional","layout"])
        for field,value in (("artifact_sha256","b"*64),
                            ("mode","layout"),("product_accepted",True),
                            ("runtime_revision","c"*40)):
            with self.subTest(field=field):
                result=replies["functional"]
                bad=Mock(return_value={**result,field:value})
                rejected=Mock()
                with self.assertRaises(ValueError):
                    inspect_browser_package(raw,runner=bad,revision=revision,
                                             browser=browser,persist=rejected)
                rejected.assert_not_called()


if __name__=="__main__":
    unittest.main()
