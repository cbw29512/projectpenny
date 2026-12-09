"""Native pilot staging planning tests; no actual board or gateway mutation."""
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
from stage_supervised_pilots import plan
from supervised_pilot_specs import PILOTS


class PilotPlanTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.products = Path(self.tmp.name).resolve()
        self.conn = sqlite3.connect(":memory:")
        self.addCleanup(self.conn.close)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("CREATE TABLE tasks(id,title,status,assignee,workspace_path,"
                          "workspace_kind,idempotency_key)")
        for key, title in (("t_15b3dc44","P01 - Verify Genesis 1 scripture source"),
                           ("t_195fa06f","Build a digital product profit calculator"),
                           ("t_36b0a252","Build first sellable digital product")):
            self.insert(key,title)

    def insert(self, key, title, *, folder="", identity=None, status="blocked"):
        self.conn.execute("INSERT INTO tasks VALUES(?,?,?,?,?,?,?)",
                          (key,title,status,"penny",str(self.products/folder),"dir",identity))

    def test_existing_originals_reused_and_six_held_cards_planned(self):
        rows = plan(self.conn,self.products)
        self.assertEqual(len(rows),7)
        self.assertEqual(rows[0]["id"],"t_195fa06f")
        self.assertEqual([r["action"] for r in rows],["reuse"]+["create"]*6)
        self.assertTrue(all(r["status"]=="blocked" for r in rows))
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0],3)

    def test_existing_project_conflict_is_reported_not_duplicated(self):
        self.insert("t_existing","Aesop fable production")
        rows = plan(self.conn,self.products)
        aesop = next(r for r in rows if r["key"]=="aesop")
        self.assertEqual(aesop["action"],"reconcile")
        self.assertEqual(aesop["matches"][0]["id"],"t_existing")

    def test_exact_existing_pilot_reused(self):
        pilot = PILOTS[0]
        self.insert("t_pilot",pilot.title,folder=pilot.folder,
                    identity="supervised-pilot-v1:"+pilot.key)
        rows = plan(self.conn,self.products)
        bible = next(r for r in rows if r["key"]=="bible")
        self.assertEqual((bible["action"],bible["id"]),("reuse","t_pilot"))

    def test_duplicate_key_and_wrong_workspace_refused(self):
        pilot = PILOTS[0]
        identity = "supervised-pilot-v1:"+pilot.key
        self.insert("t_bad",pilot.title,identity=identity)
        with self.assertRaisesRegex(ValueError,"identity conflict"):
            plan(self.conn,self.products)
        self.insert("t_dup",pilot.title,folder=pilot.folder,identity=identity)
        with self.assertRaisesRegex(ValueError,"Duplicate"):
            plan(self.conn,self.products)

    def test_missing_original_fails_closed(self):
        self.conn.execute("DELETE FROM tasks WHERE id='t_15b3dc44'")
        with self.assertRaisesRegex(ValueError,"Original card identity"):
            plan(self.conn,self.products)


if __name__ == "__main__":
    unittest.main()
