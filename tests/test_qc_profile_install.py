"""Exercise actual staged bundle reads and rollback, with native loader mocked."""
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

SCRIPTS=Path(__file__).resolve().parents[1]/"scripts"
with patch.object(sys,"path",[str(SCRIPTS),*sys.path]):
    from install_profile_rules import apply_candidate
    from manage_profile_rules import stage
    from profile_rule_bundle import verified_bundle
    from profile_rules import BEGIN, END, digest


class ProfileInstallTests(unittest.TestCase):
    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name).resolve()
        self.profile=self.root/"penny"
        self.profile.mkdir()
        self.target=self.profile/"SOUL.md"
        self.original=b"Original identity"
        self.target.write_bytes(self.original)
        self.bundle=self.root/"bundle"
        self.revision="a"*40
        block=b"\n\n".join((BEGIN,b"Managed role: penny\nSource revision: "+b"a"*40,
                           b"Approved test rules",END))
        for module in ("manage_profile_rules","profile_rule_bundle"):
            p=patch(module+".approved_block",return_value=(block,{"test":"b"*64}))
            p.start()
            self.addCleanup(p.stop)
        self.row=stage(self.root,self.revision,"penny",self.profile,self.bundle,digest(self.original))
        env=patch.dict(os.environ,{"HERMES_HOME":str(self.profile)})
        env.start()
        self.addCleanup(env.stop)

    def apply(self,verify,approved=None):
        return apply_candidate(self.root,self.revision,self.profile,self.bundle,
            approved or self.row["after_sha256"],self.root,idle=lambda:None,verify=verify)

    def test_install_exact_and_idempotent_verification(self):
        def verify(*args):
            self.assertEqual(digest(self.target.read_bytes()),self.row["after_sha256"])
            return {"status":"passed"}
        self.assertTrue(self.apply(verify)["installed"])
        self.assertEqual(self.apply(verify),{"status":"passed"})

    def test_failed_loader_restores_original(self):
        def verify(*args):
            raise ValueError("loader refused")
        with self.assertRaises(ValueError):
            self.apply(verify)
        self.assertEqual(self.target.read_bytes(),self.original)

    def test_unapproved_or_changed_live_refused(self):
        with self.assertRaises(ValueError):
            self.apply(lambda *a:{},approved="c"*64)
        self.target.write_bytes(b"Foreign edit")
        with self.assertRaises(ValueError):
            self.apply(lambda *a:{})
        self.assertEqual(self.target.read_bytes(),b"Foreign edit")

    def test_bundle_tamper_and_symlink_refused(self):
        candidate=self.bundle/"SOUL.md"
        candidate.write_bytes(b"tampered")
        with self.assertRaises(ValueError):
            verified_bundle(self.root,self.revision,"penny",self.profile,self.bundle)
        candidate.unlink()
        candidate.symlink_to(self.target)
        with self.assertRaises(OSError):
            verified_bundle(self.root,self.revision,"penny",self.profile,self.bundle)
