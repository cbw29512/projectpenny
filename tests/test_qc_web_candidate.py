"""Static candidate inventory must not imply browser execution."""
from hashlib import sha256
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from inspect_web_candidate import inspect_candidate


class WebCandidateTests(unittest.TestCase):
    def test_only_control_metadata_and_exact_artifact_identity(self):
        raw=b'<label for="price">Price</label><input id="price" value="private"><button id="go" onclick="run()">Go</button><output id="total">0</output><script>secret()</script>'
        report=inspect_candidate({"index.html":raw,"test.js":b"test()"},"index.html")
        self.assertEqual(report["artifacts"][0]["sha256"],sha256(raw).hexdigest())
        self.assertEqual(report["controls"][1],{"tag":"input","id":"price"})
        self.assertEqual(report["controls"][2],{"tag":"button","id":"go"})
        self.assertNotIn("secret",str(report))
        self.assertNotIn("private",str(report))
        self.assertFalse(report["execution_verified"])
        self.assertFalse(report["product_accepted"])

    def test_duplicate_ids_and_invalid_snapshot(self):
        report=inspect_candidate({"index.html":b'<input id="x"><div id="x"></div>'},"index.html")
        self.assertEqual(report["duplicate_ids"],["x"])
        for artifacts in ({"index.html":b"\xff"},{"index.html":"bad"},
                          {"index.html":b"x"*(256*1024+1)}):
            with self.assertRaises((ValueError,UnicodeError)):
                inspect_candidate(artifacts,"index.html")
