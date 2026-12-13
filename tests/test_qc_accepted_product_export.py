"""Exact approved product export and immutable copy regressions."""
import base64
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace as R
import unittest
from unittest.mock import Mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from export_accepted_product import accepted_bundle
from import_accepted_product import receive,validate

TASK="t_15b3dc44"


class ExportTests(unittest.TestCase):
    def setUp(self):
        self.raw=b"Accepted scripture fixture"
        self.kb=Mock()
        self.kb.get_task.return_value=R(status="done",current_run_id=None,workspace_path="/work")
        self.kb.list_runs.return_value=[R(id=21,ended_at=99,profile="qc",outcome="completed",
            metadata={"penny_review_request_sha256":"a"*64})]
        self.policy=R(submission=R(workspace="/work",archive_root="/archive",
            approved_paths=frozenset({"scripture/genesis-01.json"})),
            review=R(reviewer_profile="qc"),receipt_root="/receipt",good_root="/good",limits=object())
        self.proof=dict(status="reconciled",native_mutation=False,verdict="pass",
            task_id=TASK,reviewer_run_id=21,receipt_sha256="b"*64,revision="c"*64)
        self.reconcile=Mock(return_value=self.proof)
        self.load=Mock(return_value=({"request":"fixture"},{}))
        self.capture=Mock(return_value={"scripture/genesis-01.json":self.raw})

    def emit(self):
        return accepted_bundle(None,TASK,self.policy,self.kb,reconcile=self.reconcile,
            load=self.load,capture=self.capture,now=100)

    def test_only_verified_good_bytes_exported(self):
        row=self.emit()
        self.assertEqual(self.reconcile.call_count,2)
        self.assertTrue(self.reconcile.call_args.kwargs["read_only"])
        self.assertEqual(self.capture.call_args.kwargs["approved_workspace"],"/good/"+"a"*64)
        self.assertEqual(base64.b64decode(row["files"][0]["base64"]),self.raw)
        self.assertEqual(row["files"][0]["sha256"],sha256(self.raw).hexdigest())
        self.proof["verdict"]="fail"
        with self.assertRaises(ValueError):
            self.emit()

    def test_atomic_copy_idempotent_and_tamper_refused(self):
        row=self.emit()
        with TemporaryDirectory() as folder:
            root=Path(folder)
            target=receive(root,row,TASK)
            try:
                self.assertEqual((target/"scripture/genesis-01.json").read_bytes(),self.raw)
                self.assertEqual(receive(root,row,TASK),target)
                self.assertEqual(json.loads((target/"QC-ACCEPTANCE.json").read_text())["receipt_sha256"],"b"*64)
                file=target/"scripture/genesis-01.json"
                file.chmod(0o600)
                file.write_bytes(b"foreign")
                with self.assertRaises(ValueError):
                    receive(root,row,TASK)
                self.assertEqual(file.read_bytes(),b"foreign")
            finally:
                target.chmod(0o700)
                (target/"scripture").chmod(0o700)

    def test_traversal_and_hash_mismatch_refused(self):
        row=self.emit()
        for bad in ("../evil","/tmp/evil","CON.txt","QC-ACCEPTANCE.json"):
            row["files"][0]["path"]=bad
            with self.assertRaises(ValueError):
                validate(row,TASK)
        row["files"][0]["path"]="safe.txt"
        row["files"][0]["sha256"]="d"*64
        with self.assertRaises(ValueError):
            validate(row,TASK)

    def test_portable_directory_identity_and_manifest_collision(self):
        row=self.emit()
        first=row["files"][0]
        for paths in (("Art/one.txt","art/two.txt"),
                      ("art/One/a.txt","art/one/b.txt"),
                      ("QC-ACCEPTANCE.json/nested.txt",),
                      ("qc-acceptance.JSON/nested.txt",),
                      ("art","art/file.txt")):
            row["files"]=[{**first,"path":path} for path in paths]
            with self.subTest(paths=paths), self.assertRaises(ValueError):
                validate(row,TASK)
        row["files"]=[{**first,"path":path}
                      for path in ("Art/one.txt","Art/two.txt")]
        self.assertEqual(set(validate(row,TASK)),
                         {"Art/one.txt","Art/two.txt","QC-ACCEPTANCE.json"})
