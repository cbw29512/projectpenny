"""Offline receiver orchestration tests with a synthetic, non-agent executor."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock
from uuid import uuid4

from test_mentor_contract import lesson
from penny.business.mentor_contract import route
from penny.business.mentor_receiver_service import process
from penny.business.mentor_receiver_store import initialize, transaction
from penny.business.mentor_wire import seal_request, open_request, open_response

KEY=b"k"*32
NOW=1800000000


class MentorServiceTests(unittest.TestCase):
    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory=Path(temp.name)
        initialize(self.directory,confirmed=True)
        self.assignment=route(lesson(),available=True)["assignment"]
        self.nonce=str(uuid4())
        self.deadline=NOW+120
        self.packet=seal_request(KEY,self.assignment,self.nonce,self.deadline,now=NOW)
        self.advice={"assignment_id":self.assignment["assignment_id"],
            "procedure":"Synthetic array schema.","test_proposal":"Synthetic test case."}
        self.executor=Mock(return_value=self.advice)

    def invoke(self,packet=None,clock=lambda:NOW):
        return process(self.directory,KEY,self.packet if packet is None else packet,
                       self.executor,clock=clock)

    def test_verified_result_persisted_before_reply_and_exact_replay(self):
        def execute(assignment,deadline):
            with transaction(self.directory) as conn:
                self.assertEqual(conn.execute("SELECT phase FROM assignment").fetchone()[0],
                                 "reserved")
            return self.advice
        self.executor.side_effect=execute
        first=self.invoke()
        self.assertEqual(first["status"],"completed")
        self.assertEqual(self.invoke(),first)
        self.executor.assert_called_once_with(self.assignment,self.deadline)
        request=open_request(KEY,self.packet,now=NOW)
        self.assertEqual(open_response(KEY,request,first["reply"],now=NOW),self.advice)

    def test_executor_error_never_retries(self):
        self.executor.side_effect=RuntimeError("synthetic execution failure")
        self.assertEqual(self.invoke(),{"status":"uncertain"})
        self.assertEqual(self.invoke(),{"status":"uncertain"})
        self.executor.assert_called_once()

    def test_expired_before_or_after_execution_stays_uncertain(self):
        clock=Mock(side_effect=[NOW,self.deadline,self.deadline])
        self.assertEqual(self.invoke(clock=clock),{"status":"uncertain"})
        self.executor.assert_not_called()

    def test_late_completion_stays_uncertain(self):
        clock=Mock(side_effect=[NOW,NOW,self.deadline])
        self.assertEqual(self.invoke(clock=clock),{"status":"uncertain"})
        self.assertEqual(self.invoke(),{"status":"uncertain"})
        self.executor.assert_called_once()

    def test_unauthenticated_packet_cannot_execute_or_expire_rows(self):
        from penny.business.mentor_receiver import receive
        self.assertEqual(receive(self.directory,KEY,self.packet,now=NOW)["status"],"accepted")
        self.assertEqual(self.invoke(b"bad",clock=lambda:self.deadline),{"status":"rejected"})
        self.executor.assert_not_called()
        with transaction(self.directory) as conn:
            self.assertEqual(conn.execute("SELECT phase FROM assignment").fetchone()[0],
                             "reserved")
