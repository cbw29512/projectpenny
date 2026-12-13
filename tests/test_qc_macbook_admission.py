"""Cross-process MacBook worker admission and native deferral regressions."""
from contextlib import closing
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from penny.qc.macbook_admission import DispatchAdmission, worker_slot, MacBookSlotBusy, LOCK_NAME


class MacBookAdmissionTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.root.chmod(0o700)
        self.conn = sqlite3.connect(":memory:")
        self.addCleanup(self.conn.close)
        self.conn.execute("CREATE TABLE tasks (status TEXT, assignee TEXT)")

    def state(self):
        return DispatchAdmission(self.conn, root=self.root)

    def test_active_claim_and_dry_run_capacity(self):
        state = self.state()
        self.assertFalse(state.deferred("penny", "ready"))
        self.assertFalse((self.root / LOCK_NAME).exists())
        state.spawned("penny")
        self.assertTrue(state.deferred("qc", "review"))
        self.assertFalse(state.deferred("penny-research", "ready"))
        self.conn.execute("INSERT INTO tasks VALUES ('running', 'qc')")
        self.assertTrue(self.state().deferred("penny", "ready"))

    def test_review_reservation_does_not_block_research(self):
        state = self.state()
        state.review_reserved = True
        self.assertTrue(state.deferred("penny", "ready"))
        self.assertFalse(state.deferred("qc", "review"))
        self.assertFalse(state.deferred("penny-research", "ready"))

    def test_worker_lock_covers_terminal_tail_and_releases(self):
        with worker_slot("penny", root=self.root):
            self.assertTrue(self.state().deferred("qc", "review"))
            with self.assertRaises(MacBookSlotBusy):
                with worker_slot("qc", root=self.root):
                    self.fail("Concurrent QC admitted")
            with worker_slot("penny-research", root=self.root):
                pass
        self.assertFalse(self.state().deferred("qc", "review"))
        with worker_slot("qc", root=self.root):
            self.assertTrue(self.state().deferred("penny", "ready"))

    def test_independent_process_and_crash_release(self):
        code = (
            "import sys,time\n"
            "from penny.qc.macbook_admission import worker_slot\n"
            "with worker_slot('penny',root=sys.argv[1]):\n"
            " print('ready',flush=True)\n"
            " time.sleep(60)\n"
        )
        child = subprocess.Popen([sys.executable, "-c", code, str(self.root)],
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            import select
            self.assertTrue(select.select([child.stdout], [], [], 10)[0])
            self.assertEqual(child.stdout.readline().strip(), "ready")
            self.assertTrue(self.state().deferred("qc", "review"))
            with self.assertRaises(MacBookSlotBusy):
                with worker_slot("qc", root=self.root):
                    self.fail("Cross-process overlap")
            child.kill()
            child.wait(timeout=5)
            self.assertFalse(self.state().deferred("qc", "review"))
            with worker_slot("qc", root=self.root):
                pass
        finally:
            if child.poll() is None:
                child.kill()
                child.wait(timeout=5)
            child.stdout.close()
            child.stderr.close()

    def test_unsafe_lock_and_missing_root_fail_closed(self):
        lock = self.root / LOCK_NAME
        target = self.root / "other"
        target.write_bytes(b"")
        lock.symlink_to(target)
        self.assertTrue(self.state().deferred("penny", "ready"))
        with self.assertRaises(OSError):
            with worker_slot("qc", root=self.root):
                self.fail("Symlink accepted")
        lock.unlink()
        os.mkfifo(lock)
        self.assertTrue(self.state().deferred("qc", "review"))
        with self.assertRaises(ValueError):
            with worker_slot("penny", root=self.root):
                self.fail("FIFO accepted")
        missing = DispatchAdmission(self.conn, root=self.root / "missing")
        self.assertTrue(missing.deferred("penny", "ready"))
        self.assertFalse(missing.deferred("penny-research", "ready"))
