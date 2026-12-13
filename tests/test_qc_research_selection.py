"""Offline operator transaction tests; no root writes or subprocess inference."""
from contextlib import nullcontext
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch, Mock, call

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import select_research_model as selection


class SelectionTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.target = self.root/"endpoint"
        self.old = {selection.MODEL:b"old model",selection.ENTRY:b"old entry"}
        self.new = {selection.MODEL:b"new model",selection.ENTRY:b"new entry"}
        cfg = self.root/"deployment/research/model.json"
        cfg.parent.mkdir(parents=True)
        cfg.write_bytes(self.new[selection.MODEL])
        entry = self.root/selection.ENTRY
        entry.parent.mkdir(parents=True)
        entry.write_bytes(self.new[selection.ENTRY])
        (self.root/"previous-model.json").write_bytes(self.old[selection.MODEL])
        self.backup = self.root/"backup"
        self.backup.mkdir()
        self.installed = self.old.copy()
        self.events = []
        self.resident = Mock(side_effect=lambda mode:self.events.append(("resident",mode)))

        def install(path, raw):
            key = path.relative_to(self.target)
            self.events.append(("install",key,raw))
            self.installed[key] = raw

        for name,value in {
            "ROOT":self.root,"TARGET":self.target,
            "OLD":{p:selection.blob(b) for p,b in self.old.items()},
            "NEW":{p:selection.blob(b) for p,b in self.new.items()},
            "maintenance_slot":nullcontext,
            "protected_bytes":lambda p:self.installed[p.relative_to(self.target)],
            "atomic_install":install,"mkdtemp":lambda **kw:str(self.backup),
            "residency":self.resident,
        }.items():
            patcher=patch.object(selection,name,value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_selection_orders_entry_model_config_and_verification(self):
        selection.reconcile()
        self.assertEqual(self.events,[
            ("install",selection.ENTRY,self.new[selection.ENTRY]),
            ("resident",""),
            ("install",selection.MODEL,self.new[selection.MODEL]),
            ("resident","--verify")])
        self.assertEqual(self.installed,self.new)
        self.assertEqual((self.backup/"model.json").read_bytes(),self.old[selection.MODEL])

    def test_verification_failure_restores_exact_predecessor(self):
        self.resident.side_effect=[None,RuntimeError("GPU placement changed"),None]
        with self.assertRaisesRegex(RuntimeError,"GPU placement"):
            selection.reconcile()
        self.assertEqual(self.installed,self.old)
        self.assertEqual(self.resident.call_args_list,[call(""),call("--verify"),call("--restore")])

    def test_unexpected_installed_bytes_refuse_any_mutation(self):
        self.installed[selection.MODEL]=b"unrecognized"
        with self.assertRaisesRegex(ValueError,"Installed bytes differ"):
            selection.reconcile()
        self.assertEqual(self.events,[])
        self.resident.assert_not_called()

    def test_already_selected_verifies_without_reinstalling(self):
        self.installed=self.new.copy()
        selection.reconcile()
        self.assertEqual(self.events,[("resident","--verify")])
