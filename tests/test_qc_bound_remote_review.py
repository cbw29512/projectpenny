"""Runtime remote selection and no fallback on transport failure."""
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from penny.qc.adapter_config import AdapterConfig
from penny.qc.bound_remote_review import parse_remote, open_review_adapter
from penny.qc.remote_client import RemoteClient
from test_qc_request import LIMITS


class BoundRemoteTests(unittest.TestCase):
    def setUp(self):
        folder=TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root=Path(folder.name).resolve()
        work=root/"workspace"
        work.mkdir()
        for name in ("key","known"):
            path=root/name
            path.write_text("synthetic")
            path.chmod(0o600)
        self.row={"host":"192.0.2.1","key":str(root/"key"),"known":str(root/"known"),
                  "token":"x"*64,"max_health_age":90}
        cfg=AdapterConfig("synthetic","a"*64,8192,False,4000,1024,65536,30)
        self.policy=SimpleNamespace(remote=parse_remote(self.row,workspace=work),
            review_policy=SimpleNamespace(model=cfg,semantic_map={"plot":["story.md"]}),
            review=SimpleNamespace(worker_id="nucbox-qc"),
            submission=SimpleNamespace(workspace=str(work)),limits=LIMITS)

    def test_remote_adapter_lifetime(self):
        events=[]
        @contextmanager
        def tunnel(config):
            self.assertEqual(config["qc_port"],18883)
            self.assertEqual(config["user"],"penny-qc-link")
            events.append("open")
            try:
                yield 54321
            finally:
                events.append("closed")
        with patch("penny.qc.bound_remote_review.local_forward",tunnel), \
             patch.object(RemoteClient,"health",return_value={"status":"ready"}):
            with open_review_adapter(self.policy) as client:
                self.assertIsInstance(client,RemoteClient)
                self.assertEqual(client.transport.port,54321)
                self.assertEqual(events,["open"])
        self.assertEqual(events,["open","closed"])

    def test_local_macbook_review_uses_explicit_model_without_tunnel(self):
        # The MacBook target reuses the local adapter, never the remote proxy.
        self.policy.remote = None
        self.policy.review.worker_id = "qc"
        with patch("penny.qc.bound_remote_review.SemanticAdapter") as local, \
             patch("penny.qc.bound_remote_review.local_forward") as tunnel:
            with open_review_adapter(self.policy) as client:
                self.assertIs(client, local.return_value)
            local.assert_called_once_with(self.policy.review_policy.model)
            tunnel.assert_not_called()

    def test_local_deterministic_review_needs_no_inference_route(self):
        self.policy.remote = None
        self.policy.review.worker_id = "qc"
        self.policy.review_policy.semantic_map = {}
        with patch("penny.qc.bound_remote_review.SemanticAdapter") as local, \
             patch("penny.qc.bound_remote_review.local_forward") as tunnel:
            with open_review_adapter(self.policy) as client:
                self.assertIsNone(client)
            local.assert_not_called()
            tunnel.assert_not_called()

    def test_remote_failure_never_falls_back(self):
        with patch("penny.qc.bound_remote_review.local_forward",side_effect=OSError), \
             patch("penny.qc.bound_remote_review.SemanticAdapter") as local:
            with self.assertRaises(OSError):
                with open_review_adapter(self.policy):
                    self.fail("remote failure cannot admit review")
            local.assert_not_called()

    def test_secret_not_in_repr_and_unsafe_file_denied(self):
        self.assertNotIn(self.row["token"],repr(self.policy.remote))
        Path(self.row["key"]).chmod(0o644)
        with self.assertRaises(ValueError):
            parse_remote(self.row,workspace=self.policy.submission.workspace)
