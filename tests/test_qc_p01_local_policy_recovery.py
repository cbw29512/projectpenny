"""M07 recovery tests: exact private backup, stopped gateway, no blind replay."""
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from p01_local_policy_recovery import prepare_backup, verify_pair, recover_stopped
from bound_install_files import write_atomic
from penny.qc.private_record import open_private_root


class LocalPolicyRecoveryTests(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.backup=Path(tmp.name).resolve()/"backup"
        self.old=b"original"
        self.new=b"qualified-local"
    def prepare(self,raw):
        if raw!=self.old:
            raise ValueError("Unknown predecessor")
        return self.new
    def pair(self,current):
        return verify_pair(self.backup,current,self.new,prepare=self.prepare,open_root=open_private_root)
    def stage(self):
        return prepare_backup(self.backup,self.old,self.new,prepare=self.prepare,
                              open_root=open_private_root,write=write_atomic)
    def test_replay_before_or_after_atomic_write(self):
        self.assertEqual(self.stage(),(self.old,self.new))
        self.assertEqual(self.stage(),(self.old,self.new))
        self.assertEqual(self.pair(self.old),self.pair(self.new))
        with self.assertRaises(ValueError):
            self.pair(b"unrecognized")
    def test_incomplete_backup_is_not_overwritten(self):
        self.backup.mkdir(mode=0o700)
        write_atomic(self.backup/"original-policy.json",self.old,0o600)
        with self.assertRaises(FileNotFoundError):
            self.stage()
        self.assertFalse((self.backup/"candidate-policy.json").exists())
    def test_modified_candidate_and_symlink_refused(self):
        self.stage()
        path=self.backup/"candidate-policy.json"
        write_atomic(path,b"modified",0o600)
        with self.assertRaises(ValueError):
            self.pair(self.old)
        path.unlink()
        path.symlink_to(self.backup/"original-policy.json")
        with self.assertRaises(OSError):
            self.pair(self.old)
    def test_public_backup_refused(self):
        self.stage()
        os.chmod(self.backup,0o755)
        with self.assertRaises(ValueError):
            self.pair(self.old)
    def test_stopped_recovery_starts_only_after_verified_publication(self):
        events=[]
        pids=set()
        def record(event):
            events.append(event)
        def service(action):
            record(action)
            pids.add(42)
        def run(publish):
            recover_stopped(check=lambda:record("check"),publish=publish,
                verify=lambda:record("verify"),pids=lambda:pids,
                service=service,wait=lambda running:record("running"))
        def failed():
            raise RuntimeError("Unknown policy bytes")
        with self.assertRaises(RuntimeError):
            run(failed)
        self.assertEqual(pids,set())
        self.assertNotIn("start",events)
        events.clear()
        run(lambda:record("publish"))
        self.assertEqual(events,["check","publish","check","verify","start","running","verify"])
