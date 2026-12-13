"""Regression coverage for the browser endpoint's existing trial adapter."""
from hashlib import sha256
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from penny.qc.browser_entrypoint import build_runner


class BrowserEntrypointTests(unittest.TestCase):
    def test_candidate_is_exact_and_temporary(self):
        raw=b"<html>test</html>"
        seen=[]
        def trial(path,expected,node,host,*,mode):
            self.assertEqual(path.read_bytes(),raw)
            self.assertEqual(expected,sha256(raw).hexdigest())
            self.assertEqual(node,Path("/usr/bin/node"))
            self.assertEqual(host,"net:[123]")
            self.assertEqual(mode,"layout")
            seen.append(path)
            return {"fixture":True}
        with patch("penny.qc.browser_entrypoint.validate_environment",
                   return_value=(Path("/usr/bin/node"),"net:[123]")) as validate:
            runner=build_runner({},trial=trial)
            self.assertEqual(runner(raw,mode="layout"),{"fixture":True})
            self.assertEqual(validate.call_count,2)
        self.assertFalse(seen[0].exists())

    def test_invalid_environment_never_executes(self):
        trial=Mock()
        with patch("penny.qc.browser_entrypoint.validate_environment",
                   side_effect=ValueError("not isolated")):
            with self.assertRaises(ValueError):
                build_runner({},trial=trial)
        trial.assert_not_called()

    def test_recheck_prevents_execution_after_environment_change(self):
        trial=Mock()
        with patch("penny.qc.browser_entrypoint.validate_environment",
                   side_effect=[(Path("/usr/bin/node"),"net:[123]"),
                                ValueError("namespace changed")]):
            runner=build_runner({},trial=trial)
            with self.assertRaises(ValueError):
                runner(b"<html/>",mode="functional")
        trial.assert_not_called()
