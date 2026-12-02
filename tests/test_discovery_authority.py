"""Permit administration uses existing lock and requires explicit consent."""
import unittest
from contextlib import contextmanager
from unittest.mock import Mock, patch
from uuid import uuid4

from penny.business.discovery_authority import arm, revoke, status


class DiscoveryAuthorityTests(unittest.TestCase):
    def setUp(self):
        self.conn=Mock()
        self.control={"paused":False}
        self.reviewer=uuid4()
        self.now=10000

    @contextmanager
    def transaction(self,_dsn):
        yield self.conn,self.control,self.now

    def test_invalid_confirmation_or_duration_never_connects(self):
        with patch("penny.business.discovery_authority.locked") as lock:
            self.assertFalse(arm("test",self.reviewer,seconds=100))
            self.assertFalse(arm("test",self.reviewer,seconds=86401,confirmed=True))
            self.assertFalse(arm("test",self.reviewer,seconds=True,confirmed=True))
            lock.assert_not_called()

    def test_arm_records_bounded_expiry(self):
        self.conn.execute.return_value.fetchone.return_value={"enabled":True,"uncertain":False}
        with patch("penny.business.discovery_authority.locked",self.transaction):
            self.assertTrue(arm("test",self.reviewer,seconds=3600,confirmed=True))
            self.assertEqual(self.conn.execute.call_args.args[1],(self.reviewer,10000,13600))

    def test_uncertain_gate_blocks(self):
        self.conn.execute.return_value.fetchone.return_value={"enabled":True,"uncertain":True}
        with patch("penny.business.discovery_authority.locked",self.transaction):
            self.assertFalse(arm("test",self.reviewer,seconds=3600,confirmed=True))
            self.assertEqual(self.conn.execute.call_count,1)

    def test_expired_permit(self):
        self.conn.execute.return_value.fetchone.return_value={"issued_at":10,"expires_at":20}
        with patch("penny.business.discovery_authority.locked",self.transaction):
            self.assertEqual(status("test"),{"status":"expired","remaining_seconds":0})

    def test_revocation_needs_no_identity(self):
        with patch("penny.business.discovery_authority.locked",self.transaction), \
             patch("penny.business.discovery_authority.authorize") as authorize:
            self.assertTrue(revoke("test"))
            authorize.assert_not_called()
            self.conn.execute.assert_called_once_with("DELETE FROM discovery_planner_permit WHERE singleton")
