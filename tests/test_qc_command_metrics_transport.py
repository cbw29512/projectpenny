"""Native usage projection and frozen report telemetry controls."""
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from penny.qc.command_metrics_transport import PASS_REPORT, validate_agent_usage, validate_qualification
from scripts.read_hermes_agent_usage import read_usage


class CommandMetricsTests(unittest.TestCase):
    def test_read_only_role_scoped_route(self):
        with TemporaryDirectory() as folder:
            home = Path(folder)
            db_path = home/"profiles/penny/state.db"
            db_path.parent.mkdir(parents=True)
            with sqlite3.connect(db_path) as db:
                db.executescript("""
                CREATE TABLE sessions(id TEXT PRIMARY KEY, profile_name TEXT);
                CREATE TABLE session_model_usage(session_id TEXT, model TEXT,
                    input_tokens INTEGER, output_tokens INTEGER, api_call_count INTEGER,
                    last_seen REAL, task TEXT, billing_provider TEXT,
                    billing_base_url TEXT, billing_mode TEXT);
                INSERT INTO sessions VALUES('a','penny'),('b','qc');
                INSERT INTO session_model_usage VALUES
                    ('a','penny:latest',123,45,2,990,'','','',''),
                    ('a','other',999,999,1,999,'compression','','',''),
                    ('b','other',999,999,1,999,'','','','');
                """)
            original = db_path.read_bytes()
            result = read_usage(home,"penny",now=1000)
            self.assertEqual(result["input_tokens"],123)
            self.assertEqual(result["output_tokens"],45)
            self.assertEqual(result["observed_at"],990)
            self.assertEqual(db_path.read_bytes(),original)
            self.assertIsNone(read_usage(home,"qc",now=1000))
            self.assertIsNone(validate_agent_usage(result,1046,"penny"))
            self.assertIsNone(validate_agent_usage(result,1000,"qc"))
            self.assertIsNone(validate_agent_usage({**result,"prompt":"private"},1000,"penny"))

    def test_usage_closes_connections_on_success_and_query_failure(self):
        """Keep connections alive to prove explicit closure, not garbage collection."""
        with TemporaryDirectory() as folder:
            home = Path(folder)
            db_path = home / "profiles/penny-research/state.db"
            db_path.parent.mkdir(parents=True)
            with closing(sqlite3.connect(db_path)) as db:
                db.execute("PRAGMA journal_mode=WAL")
                db.executescript("""
                    CREATE TABLE sessions(id TEXT PRIMARY KEY, profile_name TEXT);
                    CREATE TABLE session_model_usage(session_id TEXT, model TEXT,
                        input_tokens INTEGER, output_tokens INTEGER, api_call_count INTEGER,
                        last_seen REAL, task TEXT, billing_provider TEXT,
                        billing_base_url TEXT, billing_mode TEXT);
                    INSERT INTO sessions VALUES('a','penny-research');
                    INSERT INTO session_model_usage VALUES
                        ('a','research-model',123,45,2,990,'','','','');
                """)
            connect = sqlite3.connect
            opened = []

            def track(*args, **kwargs):
                db = connect(*args, **kwargs)
                opened.append(db)
                return db

            # Retain strong references so cyclic GC cannot hide a missing close.
            try:
                with patch("scripts.read_hermes_agent_usage.sqlite3.connect", side_effect=track):
                    for _ in range(200):
                        self.assertIsNotNone(read_usage(home, "research", now=1000))
                with closing(connect(db_path)) as db:
                    db.execute("DROP TABLE session_model_usage")
                    db.commit()
                with patch("scripts.read_hermes_agent_usage.sqlite3.connect", side_effect=track):
                    with self.assertLogs("scripts.read_hermes_agent_usage", level="WARNING"):
                        self.assertIsNone(read_usage(home, "research", now=1000))
                self.assertEqual(len(opened), 201)
                for db in opened:
                    with self.assertRaises(sqlite3.ProgrammingError):
                        db.execute("SELECT 1")
            finally:
                for db in opened:
                    db.close()

    def test_frozen_qualification_not_authorization(self):
        row = {"schema":"penny-qc-qualification/v1","report_sha256":PASS_REPORT,
               "model":"gpt-oss:20b","case_count":100,"correct":100,"valid":100,
               "grounded":100,"critical_accepts":0,"input_tokens":100000,
               "output_tokens":20000,"case_seconds":600.5,"production_authorized":False}
        self.assertEqual(validate_qualification(row),row)
        for change in ({"production_authorized":True},{"correct":99},{"output_tokens":500000},
                       {"report_sha256":"a"*64},{"case_seconds":float("nan")}):
            self.assertIsNone(validate_qualification({**row,**change}))
