"""Real policy loader web admission and route regression; synthetic authority only."""
from copy import deepcopy
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

from penny.qc.adapter_config import AdapterConfig
from penny.qc.bound_runtime_policy import validate_policy
from penny.qc.bound_review_route import select_review_route
from penny.qc.browser_ssh import BrowserLink
from penny.qc.common import ValidationLimits
from penny.qc.web_review_worker import CHECKS


class CommissionedWebPolicyTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name).resolve()
        roots = {name: base / name for name in
                 ("policy", "workspace", "archive", "logs", "receipts", "good")}
        for path in roots.values():
            path.mkdir(mode=0o700)
        db = base / "board.db"
        db.touch()
        key, pin = base / "key", base / "pin"
        key.write_bytes(b"test identity")
        pin.write_bytes(b"test host")
        self.cfg = BrowserLink("192.0.2.1", str(key), str(pin))
        self.root = roots["policy"]
        self.task = "calculator"
        self.row = {
            "schema": "penny.native-web-policy/v2", "board": "penny-business",
            "task_id": self.task, "db": str(db),
            "submission": {"board": "penny-business", "producer_profile": "penny",
                "reviewer_profile": "qc", "workspace": str(roots["workspace"]),
                "archive_root": str(roots["archive"]), "approved_paths": ["index.html"],
                "contract_id": "calculator", "contract_version": "1",
                "criteria": [["math", "Correct calculations"], ["layout", "Responsive layout"]]},
            "review": {"board": "penny-business", "reviewer_profile": "qc",
                       "worker_id": "qc", "correction_limit": 1},
            "limits": asdict(ValidationLimits(100000,4,10000,40000,10,10,10,10,10,500,200)),
            "review_policy": {"required_check_ids": sorted(CHECKS), "semantic_map": {},
                "execution_map": {"math": ["profit-browser-functional"],
                                  "layout": ["browser-responsive-layout"]},
                "model": asdict(AdapterConfig("test","a"*64,8192,False,10000,512,10000,10)),
                "principal": "qc"},
            "reference": {"schema": "penny.profit-web-reference/v1", "path": "index.html"},
            "artifact_kinds": {"index.html": "source"}, "log_root": str(roots["logs"]),
            "receipt_root": str(roots["receipts"]), "good_root": str(roots["good"]),
            "browser": {"credential_sha256": "a"*64},
            "commissioning": {"schema": "penny.browser-commissioning/v1",
                "authority": "owner-approved-physical-and-role-isolation",
                "task_id": self.task, "credential_sha256": "a"*64,
                "runtime_revision": "b"*40, "browser": "Chrome/159.0.8154.58",
                "identity_sha256": sha256(key.read_bytes()).hexdigest(),
                "known_hosts_sha256": sha256(pin.read_bytes()).hexdigest(),
                "diagnostic_sha256": "c"*64, "host_isolation_sha256": "d"*64,
                "reviewer_isolation_sha256": "e"*64},
        }

    def test_legacy_and_missing_authority_stay_held(self):
        legacy = deepcopy(self.row)
        legacy["schema"] = "penny.native-web-policy/v1"
        del legacy["commissioning"]
        with self.assertRaisesRegex(ValueError, "commissioning not established"):
            validate_policy(legacy, self.task, root=self.root)
        legacy["schema"] = self.row["schema"]
        with self.assertRaises(ValueError):
            validate_policy(legacy, self.task, root=self.root)

    def test_commissioned_policy_selects_revision_pinned_route_after_claim(self):
        policy = validate_policy(self.row, self.task, root=self.root)
        calls = []
        transport = Mock(return_value={"browser": policy.browser_commissioning.browser,
                                       "runtime_revision": "b"*40})
        def claim(*args, **kwargs):
            calls.append("claim")
        def read(*args, **kwargs):
            self.assertEqual(calls, ["claim"])
            calls.append("credential")
            return self.cfg
        def open_runner(cfg, *, protected_paths, runtime_revision):
            self.assertEqual(runtime_revision, "b"*40)
            calls.append("transport")
            return transport
        web = Mock()
        execute, options = select_review_route(None, {"task_id":self.task}, policy,
            claim=claim, text_executor=Mock(), scripture_executor=Mock(),
            web_executor=web, read_reference=read, open_runner=open_runner)
        self.assertIs(execute, web)
        self.assertEqual(calls, ["claim", "credential", "transport", "claim"])
        options["trusted_runner"](b"fixture", mode="layout")
        transport.assert_called_once_with(b"fixture", mode="layout")

        refused = Mock(side_effect=ValueError("stale claim"))
        read_ref = Mock()
        with self.assertRaisesRegex(ValueError, "stale claim"):
            select_review_route(None, {"task_id":self.task}, policy,
                claim=refused, text_executor=Mock(), scripture_executor=Mock(),
                web_executor=web, read_reference=read_ref, open_runner=Mock())
        read_ref.assert_not_called()


if __name__ == "__main__":
    unittest.main()
