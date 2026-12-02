"""Mocked service boundary checks; no production login or timer."""
import unittest
from unittest.mock import MagicMock, patch
from uuid import uuid4
from penny.runtime.discovery_tick import tick
from penny.runtime.learning_planner_audit import verify_discovery_login

DSN="host=127.0.0.1 dbname=penny user=penny_discovery_planner"


class DiscoveryTickTests(unittest.TestCase):
    def test_operator_refused_before_connection(self):
        with patch("penny.runtime.discovery_tick.psycopg.connect") as connect:
            with self.assertRaises(PermissionError):
                tick("host=127.0.0.1 dbname=penny user=penny_rehearsal")
            connect.assert_not_called()

    def test_failed_audit_never_admits(self):
        with patch("penny.runtime.discovery_tick.psycopg.connect") as connect, \
             patch("penny.runtime.discovery_tick.verify_discovery_login",return_value=False):
            conn=connect.return_value.__enter__.return_value
            with self.assertRaises(PermissionError):
                tick(DSN)
            self.assertEqual(conn.execute.call_count,2)

    def test_valid_receipt(self):
        task=uuid4()
        with patch("penny.runtime.discovery_tick.psycopg.connect") as connect, \
             patch("penny.runtime.discovery_tick.verify_discovery_login",return_value=True):
            conn=connect.return_value.__enter__.return_value
            conn.execute.return_value.fetchall.return_value=[("accept",task)]
            self.assertEqual(tick(DSN),("accept",task))

    def test_idle_statuses_do_not_admit(self):
        for status in ("permit_required", "day_already_requested",
                       "candidate_review_required", "unfinished_business",
                       "business_draft_quota", "resting", "blocked", "busy"):
            with self.subTest(status=status), \
                 patch("penny.runtime.discovery_tick.psycopg.connect") as connect, \
                 patch("penny.runtime.discovery_tick.verify_discovery_login", return_value=True):
                conn=connect.return_value.__enter__.return_value
                conn.execute.return_value.fetchall.return_value=[(status,None)]
                self.assertEqual(tick(DSN),(status,None))
                conn.execute.assert_called_with("SELECT * FROM public.penny_discovery_plan()")

    def test_learning_login_refused(self):
        with patch("penny.runtime.discovery_tick.psycopg.connect") as connect:
            with self.assertRaises(PermissionError):
                tick("host=127.0.0.1 dbname=penny user=penny_learning_planner")
            connect.assert_not_called()

    def test_invalid_receipt_rolls_back(self):
        with patch("penny.runtime.discovery_tick.psycopg.connect") as connect, \
             patch("penny.runtime.discovery_tick.verify_discovery_login",return_value=True):
            conn=connect.return_value.__enter__.return_value
            conn.execute.return_value.fetchall.return_value=[("accept",None)]
            with self.assertRaises(RuntimeError):
                tick(DSN)
            self.assertIs(connect.return_value.__exit__.call_args.args[0],RuntimeError)


class AuditTests(unittest.TestCase):
    def setUp(self):
        self.conn=MagicMock()
        self.row=("penny_discovery_planner","penny_discovery_planner","penny",
                  ["public"],True,False,False,False,False,True,False)
        self.routine=(True,True,["search_path=pg_catalog, public, pg_temp"],
                      "penny_discovery_owner",False,False,False)

    def check(self,row=None,relation=False,routines=None):
        results=[self.row if row is None else row,(False,),(relation,)]
        mocks=[]
        for result in results:
            m=MagicMock()
            m.fetchone.return_value=result
            mocks.append(m)
        m=MagicMock()
        m.fetchall.return_value=[self.routine] if routines is None else routines
        self.conn.execute.side_effect=mocks+[m]
        return verify_discovery_login(self.conn)

    def test_only_expected_login_and_routine(self):
        self.assertTrue(self.check())

    def test_direct_table_permission_refused(self):
        self.assertFalse(self.check(relation=True))

    def test_extra_routine_refused(self):
        self.assertFalse(self.check(routines=[self.routine,self.routine]))

    def test_wrong_lane_owner_refused(self):
        row=list(self.routine)
        row[3]="penny_learning_owner"
        self.assertFalse(self.check(routines=[tuple(row)]))

    def test_database_temp_refused(self):
        row=list(self.row)
        row[7]=True
        self.assertFalse(self.check(row=tuple(row)))
