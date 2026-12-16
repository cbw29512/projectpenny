"""Disposable native DB and repository-derived migration acceptance tests."""
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"scripts"))
from dashboard_run_evidence import project_run, valid_run
from patch_active_queue_admission import patch_python, patch_js
from patch_active_card_evidence import patch_evidence, patch_lanes
from stage_owner_dashboard_truth import stage, upgrade_reader, upgrade_js
from active_screen_install import restore


class TruthTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.db.executescript("""
        CREATE TABLE tasks(id TEXT PRIMARY KEY,current_run_id INTEGER);
        CREATE TABLE task_runs(id INTEGER PRIMARY KEY,task_id TEXT,
            ended_at INTEGER,outcome TEXT,status TEXT);
        INSERT INTO tasks VALUES('garden',NULL);
        INSERT INTO task_runs VALUES(1,'garden',80,'timed_out','timed_out');
        INSERT INTO task_runs VALUES(2,'other',90,'completed','completed');
        """)
        self.card = {"id":"garden","status":"blocked"}

    def tearDown(self):
        self.db.close()

    def test_timeout_not_success(self):
        row = project_run(self.db,self.card,100)
        self.assertEqual(row,{"claim":"none","last_run":{
            "id":1,"ended_at":80,"outcome":"timed_out","source":"outcome"}})
        self.assertTrue(valid_run(row,100))

    def test_new_claim_does_not_erase_previous_failure(self):
        self.db.execute("INSERT INTO task_runs VALUES(3,'garden',NULL,NULL,'running')")
        self.db.execute("UPDATE tasks SET current_run_id=3 WHERE id='garden'")
        self.card["status"]="running"
        row=project_run(self.db,self.card,100)
        self.assertEqual(row["claim"],"recorded")
        self.assertEqual(row["last_run"]["outcome"],"timed_out")
        self.db.execute("UPDATE task_runs SET ended_at=95 WHERE id=3")
        self.assertEqual(project_run(self.db,self.card,100)["claim"],"inconsistent")

    def test_inconsistent_and_missing_schema(self):
        self.card["status"]="running"
        self.assertEqual(project_run(self.db,self.card,100)["claim"],"inconsistent")
        self.db.execute("DROP TABLE task_runs")
        self.assertEqual(project_run(self.db,self.card,100),{"claim":"unknown","last_run":None})

    def test_unknown_and_future_outcome(self):
        self.db.execute("UPDATE task_runs SET outcome='private diagnostic' WHERE id=1")
        row=project_run(self.db,self.card,100)
        self.assertEqual(row["last_run"]["outcome"],"unknown")
        self.assertNotIn("private",json.dumps(row))
        self.assertFalse(valid_run(row,79))
        self.assertIsNone(project_run(self.db,self.card,79)["last_run"])

    def test_status_fallback_and_read_only(self):
        self.db.execute("UPDATE task_runs SET outcome=NULL WHERE id=1")
        self.db.execute("PRAGMA query_only=ON")
        row=project_run(self.db,self.card,100)
        self.assertEqual(row["last_run"]["source"],"status")
        self.assertEqual(row["last_run"]["outcome"],"timed_out")

    def test_migrate_actual_repository_v3(self):
        scripts=ROOT/"scripts"
        read=lambda name:(scripts/name).read_text()
        v3=patch_evidence(patch_python(read("active_company_cards.py")),read("active_card_evidence.py"))
        v4=upgrade_reader(v3,read("dashboard_run_evidence.py"))
        ns={"__name__":"fixture"}
        exec(v4,ns)
        self.assertIn("project_run(conn,card,sampled)",ns["REMOTE"])
        card=dict(id="garden",title="Garden film",status="blocked",assignee="penny",
            admission="not_applicable",receipt="not_applicable",input_requested=False)
        card.update(project_run(self.db,self.card,100))
        feed={"schema":"penny-native-cards/v4","sampled_at":100,"cards":[card]}
        self.assertIsNotNone(ns["validate"](feed,100))
        self.assertIsNone(ns["validate"](feed,146))
        card["last_run"]["outcome"]="raw diagnostic"
        self.assertIsNone(ns["validate"](feed,100))
        with self.assertRaises(ValueError):
            upgrade_reader(v4,read("dashboard_run_evidence.py"))
        old=patch_lanes(patch_js(read("active_company_cards.js")))+"\n"+read("slim_active_company_screen.js")
        new=upgrade_js(old,read("owner_dashboard_truth.js"))
        subprocess.run(["node","--check"],input=new,text=True,check=True)
        self.assertEqual(new.count("function renderCompanyMetrics("),1)
        self.assertEqual(new.count("function renderPennyCards("),1)


    def test_stage_install_restore_disposable_dashboard(self):
        scripts=ROOT/"scripts"
        read=lambda name:(scripts/name).read_text()
        v3=patch_evidence(patch_python(read("active_company_cards.py")),read("active_card_evidence.py"))
        old=patch_lanes(patch_js(read("active_company_cards.js")))+"\n"+read("slim_active_company_screen.js")
        with TemporaryDirectory() as tmp:
            base=Path(tmp)
            live=base/"live"
            work=base/"work"
            (live/"studio").mkdir(parents=True)
            (live/"web").mkdir()
            work.mkdir()
            reader=live/"studio/active_company_cards.py"
            app=live/"web/app.js"
            reader.write_text(v3)
            app.write_text(old)
            result=stage(live,work)
            self.assertEqual(result["status"],"staged")
            self.assertEqual(reader.read_text(),v3)
            self.assertEqual(app.read_text(),old)
            work2=base/"work2"
            work2.mkdir()
            result=stage(live,work2,apply=True)
            self.assertEqual(result["status"],"installed")
            self.assertIn("penny-native-cards/v4",reader.read_text())
            self.assertIn("pennyTruthProject",app.read_text())
            restore(live,work2)
            self.assertEqual(reader.read_text(),v3)
            self.assertEqual(app.read_text(),old)

if __name__=="__main__":
    unittest.main()
