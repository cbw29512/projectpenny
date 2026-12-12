"""Owner-held cold model startup never evicts or downloads a model."""
from contextlib import nullcontext
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from p01_local_model_startup import ensure_resident, require_macbook_idle, warm_held
from p01_local_policy_candidate import LOCAL
from penny.qc.adapter_config import AdapterConfig
from penny.qc.semantic_adapter import validate_residency


class LocalModelStartupTests(unittest.TestCase):
    def setUp(self):
        self.cfg=AdapterConfig(**LOCAL)
        self.row={"name":self.cfg.model,"digest":self.cfg.model_digest,
                  "context_length":self.cfg.context}
        self.resident=[]
        self.tags=[dict(self.row)]
        self.calls=[]
        self.idle=Mock()
    def request(self,path,payload=None,**kw):
        self.calls.append((path,payload))
        if path=="/api/ps":
            return {"models":self.resident}
        if path=="/api/tags":
            return {"models":self.tags}
        if path=="/api/chat":
            self.assertEqual(payload,{"model":self.cfg.model,"messages":[],
                "stream":False,"keep_alive":-1,"options":{"num_ctx":self.cfg.context}})
            self.resident=[self.row]
            return {}
        self.fail("Unexpected request")
    def start(self):
        return ensure_resident(self.cfg,transport=self.request,
            validate=validate_residency,idle=self.idle)
    def test_cold_start_then_exact_residency_reuse(self):
        self.assertTrue(self.start()["model_started"])
        self.assertEqual(sum(p=="/api/chat" for p,_ in self.calls),1)
        self.idle.assert_called_once()
        self.assertFalse(self.start()["model_started"])
        self.assertEqual(sum(p=="/api/chat" for p,_ in self.calls),1)
    def test_other_model_or_wrong_context_refuses_without_load(self):
        for rows in ([{"name":"other"}],[{**self.row,"context_length":8192}],
                     [self.row,{"name":"other"}]):
            self.resident=rows
            self.calls.clear()
            with self.assertRaises(ValueError):
                self.start()
            self.assertEqual(self.calls,[("/api/ps",None)])
        self.idle.assert_not_called()
    def test_missing_or_wrong_digest_never_loads(self):
        for tags in ([],[{**self.row,"digest":"0"*64}],[self.row,self.row]):
            self.tags=tags
            self.calls.clear()
            with self.assertRaises(ValueError):
                self.start()
            self.assertEqual([p for p,_ in self.calls],["/api/ps","/api/tags"])
    def test_active_client_refused(self):
        self.idle.side_effect=RuntimeError("busy")
        with self.assertRaises(RuntimeError):
            self.start()
        self.assertFalse(any(p=="/api/chat" for p,_ in self.calls))
    def test_lsof_fail_closed(self):
        for code,out,err in ((0,"connection",""),(2,"","error"),(1,"","warning")):
            with self.assertRaises(RuntimeError):
                require_macbook_idle(run=Mock(return_value=SimpleNamespace(
                    returncode=code,stdout=out,stderr=err)))
        require_macbook_idle(run=Mock(return_value=SimpleNamespace(
            returncode=1,stdout="",stderr="")))
    def test_model_appearing_during_idle_check_never_evicted(self):
        def race():
            self.resident=[{"name":"other"}]
        self.idle.side_effect=race
        with self.assertRaises(RuntimeError):
            self.start()
        self.assertFalse(any(p=="/api/chat" for p,_ in self.calls))

    def test_changed_maintenance_boundary_refuses_before_model_request(self):
        slot=Mock(return_value=nullcontext())
        pair=Mock()
        with self.assertRaisesRegex(ValueError,"Maintenance boundary changed"):
            warm_held(self.cfg,slot=slot,check=Mock(),unchanged=lambda:False,
                pair=pair,transport=self.request,validate=validate_residency)
        slot.assert_called_once_with("qc")
        pair.assert_not_called()
        self.assertEqual(self.calls,[])
