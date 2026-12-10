"""Native backlog priority preserves all existing work and held admission."""
from contextlib import contextmanager
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from owner_backlog_specs import PROJECTS, PREFIX
from stage_owner_backlog import PARENTS, stage


class NativeFixture:
    @contextmanager
    def write_txn(self,conn):
        with conn:
            yield
    def create_task(self,conn,**kw):
        tid="new-"+kw["idempotency_key"]
        conn.execute("INSERT INTO tasks VALUES (?,?,?,?,?,?,?,?)",
            (tid,kw["title"],kw["initial_status"],kw["assignee"],
             kw["workspace_path"],kw["workspace_kind"],kw["idempotency_key"],kw["priority"]))
        conn.executemany("INSERT INTO task_links VALUES (?,?)",
                         [(pid,tid) for pid in kw["parents"]])
        return tid
    def parent_ids(self,conn,tid):
        return [r[0] for r in conn.execute("SELECT parent_id FROM task_links WHERE child_id=?",(tid,))]
    def get_task(self,conn,tid):
        return SimpleNamespace(**dict(conn.execute("SELECT * FROM tasks WHERE id=?",(tid,)).fetchone()))


class BacklogPriorityTests(unittest.TestCase):
    def test_primary_priority_preserves_other_cards(self):
        with TemporaryDirectory() as folder, sqlite3.connect(":memory:") as conn:
            conn.row_factory=sqlite3.Row
            conn.execute("CREATE TABLE tasks(id TEXT,title TEXT,status TEXT,assignee TEXT,"
                         "workspace_path TEXT,workspace_kind TEXT,idempotency_key TEXT,priority INTEGER)")
            conn.execute("CREATE TABLE task_links(parent_id TEXT,child_id TEXT)")
            for tid,title in PARENTS.items():
                conn.execute("INSERT INTO tasks VALUES (?,?,?,?,?,?,?,?)",
                             (tid,title,"blocked","penny",folder+"/"+tid,"dir",None,17))
            conn.commit()
            initial=[tuple(r) for r in conn.execute("SELECT * FROM tasks")]
            fixture=NativeFixture()
            root=Path(folder).resolve()
            dry=stage(conn,root,fixture)
            self.assertEqual(initial,[tuple(r) for r in conn.execute("SELECT * FROM tasks")])
            self.assertEqual(len(dry),len(PROJECTS))
            staged=stage(conn,root,fixture,apply=True)
            main=next(r for r in staged if r["key"]=="faceless-youtube-pilot")
            self.assertEqual(main["native_priority"],300)
            self.assertTrue(all(r["native_priority"]==0 for r in staged if r is not main))
            self.assertEqual(initial,[tuple(r) for r in conn.execute("SELECT * FROM tasks WHERE id IN ("+
                ",".join("?" for _ in PARENTS)+")",tuple(PARENTS))])
            self.assertEqual(conn.execute("SELECT count(*) FROM tasks WHERE status!='blocked'").fetchone()[0],0)
            conn.execute("UPDATE tasks SET priority=3 WHERE id=?",(main["id"],))
            conn.commit()
            replay=stage(conn,root,fixture,apply=True)
            row=next(r for r in replay if r["key"]==main["key"])
            self.assertEqual(row["action"],"reuse")
            self.assertEqual(row["native_priority"],3)
            self.assertTrue(row["priority_reconciliation_required"])
            self.assertEqual(conn.execute("SELECT count(*) FROM tasks").fetchone()[0],len(PARENTS)+len(PROJECTS))

            # A preexisting card with a lost dependency must not be silently
            # accepted as correctly queued, and no new card is created.
            conn.execute("DELETE FROM task_links WHERE child_id=?",(
                next(r["id"] for r in staged if r["key"]=="aesop-catalog"),))
            conn.commit()
            with self.assertRaises(ValueError):
                stage(conn,root,fixture,apply=True)
            self.assertEqual(conn.execute("SELECT count(*) FROM tasks").fetchone()[0],len(PARENTS)+len(PROJECTS))
