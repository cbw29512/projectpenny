"""Native blocked work is not automatically an owner decision or safe retry."""
import json
from pathlib import Path
import sqlite3
import sys
import unittest
from unittest.mock import Mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from inspect_native_blockers import inspect,classify


class BlockerTests(unittest.TestCase):
    def test_native_evidence_routes_and_read_only(self):
        with sqlite3.connect(":memory:") as conn:
            conn.row_factory=sqlite3.Row
            conn.executescript("""
            CREATE TABLE tasks(id,title,status,assignee,priority,block_kind,
                block_recurrences,consecutive_failures,current_run_id,body);
            CREATE TABLE task_links(parent_id,child_id);
            CREATE TABLE task_events(id,task_id,kind,run_id,payload);
            CREATE TABLE task_runs(id,task_id,profile,status,outcome,summary,error);
            """)
            conn.executemany("INSERT INTO tasks VALUES(?,?,?,?,?,?,?,?,?,?)",[
                ("t_a","Calculator","blocked","penny",200,"needs_input",2,0,None,"Original brief"),
                ("t_b","Video","blocked","penny",100,None,0,0,None,"Video brief"),
                ("t_c","Other","blocked","penny",0,"needs_input",1,0,None,"Other"),
                ("t_d","Parent","done","penny",0,None,0,0,None,"Parent"),
                ("t_e","Failed","triage","penny",0,None,3,3,None,"Repair")])
            conn.execute("INSERT INTO task_events VALUES(1,'t_a','blocked',7,?)",
                (json.dumps({"requested_kind":"dependency","reason":"Missing parent"}),))
            conn.execute("INSERT INTO task_events VALUES(2,'t_c','blocked',8,?)",
                (json.dumps({"reason":"Owner decision requested"}),))
            conn.execute("INSERT INTO task_runs VALUES(7,'t_a','penny','blocked','blocked','Prior attempt','worker secret detail')")
            conn.commit()
            conn.execute("PRAGMA query_only=ON")
            load=Mock(side_effect=FileNotFoundError)
            proposal=Mock(return_value=None)
            redact=lambda s:s
            rows=inspect(conn,load_product=load,load_proposal=proposal,redact=redact)
            by_id={r["id"]:r for r in rows}
            self.assertEqual(by_id["t_a"]["route"],"engineering_dependency_reconciliation")
            self.assertEqual(by_id["t_b"]["route"],"engineering_policy_missing")
            self.assertEqual(by_id["t_b"]["policy_error"],"Protected policy or required input missing")
            self.assertEqual(by_id["t_c"]["route"],"engineering_policy_missing")
            self.assertEqual(by_id["t_c"]["block_kind"],"needs_input")
            self.assertEqual(classify({"id":"t_c","status":"blocked",
                "block_kind":"needs_input","current_run_id":None},[],
                "valid",{}),"input_request_triage")
            self.assertEqual(by_id["t_e"]["route"],"engineering_retry_breaker")
            self.assertNotIn("assignment",by_id["t_a"])
            one=inspect(conn,load_product=load,load_proposal=proposal,redact=redact,task_id="t_a")[0]
            self.assertEqual(one["assignment"],"Original brief")
            self.assertEqual(one["latest_run"]["id"],7)
            self.assertEqual(one["latest_run"]["error"],"worker secret detail")
            scrubbed=inspect(conn,load_product=load,load_proposal=proposal,
                redact=lambda s:s.replace("secret","[redacted]"),task_id="t_a")[0]
            self.assertEqual(scrubbed["latest_run"]["error"],"worker [redacted] detail")
            self.assertEqual(one["event"]["reason"],"Missing parent")
            self.assertEqual(conn.execute("SELECT count(*) FROM tasks").fetchone()[0],5)
            invalid=inspect(conn,load_product=Mock(side_effect=ValueError("secret detail")),
                load_proposal=proposal,redact=lambda s:s.replace("secret","[redacted]"),task_id="t_b")[0]
            self.assertEqual(invalid["policy"],"invalid")
            self.assertEqual(invalid["policy_error"],"ValueError: [redacted] detail")

    def test_unfinished_parent_does_not_create_downstream_repair_work(self):
        row={"id":"t_child","status":"blocked","block_kind":None,
             "current_run_id":None}
        self.assertEqual(classify(row,[{"status":"blocked"}],"missing",{}),
                         "wait_for_parent")
        self.assertEqual(classify(row,[{"status":"done"}],"missing",{}),
                         "engineering_policy_missing")

    def test_owner_inspector_loads_default_email_environment(self):
        source=(Path(__file__).resolve().parents[1]/"scripts/inspect_native_blockers.py").read_text()
        self.assertLess(source.index('os.environ["HERMES_HOME"]'),source.index("load_hermes_dotenv("))
        self.assertLess(source.index("load_hermes_dotenv("),source.index("email=load_gateway_config("))
        self.assertIn("load_external_secrets=False",source)
