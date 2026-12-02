"""Integrate durable NucBox dispatch with a synthetic authenticated remote receiver."""
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import Mock, patch

import psycopg
from database_fixture import DSN, DatabaseFixture
import test_mentor_queue as fixture
from penny.business.mentor_dispatch import dispatch
from penny.business.mentor_receiver_service import process
from penny.business.mentor_receiver_store import initialize
from penny.business.mentor_wire import seal_request, open_request, open_response

KEY=b"k"*32


@unittest.skipUnless(DSN,"disposable PostgreSQL not configured")
class MentorDispatchTests(DatabaseFixture):
    start=fixture.MentorQueueTests.start
    prepare=fixture.MentorQueueTests.prepare
    failed_retry=fixture.MentorQueueTests.failed_retry
    admitted=fixture.MentorQueueTests.admitted

    def test_persistent_queue_to_authenticated_receiver_and_back(self):
        _,_,key,args=self.admitted()
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        directory=Path(temp.name)
        initialize(directory,confirmed=True)
        advice={"assignment_id":key,"procedure":"Synthetic schema.",
                "test_proposal":"Synthetic test."}
        executor=Mock(return_value=advice)
        def exchange_once(assignment,nonce,deadline):
            # Wire/receiver are real; this fixture does not open a network socket.
            now=int(time.time())
            packet=seal_request(KEY,assignment,nonce,deadline,now=now)
            request=open_request(KEY,packet,now=now)
            result=process(directory,KEY,packet,executor)
            return open_response(KEY,request,result["reply"],now=int(time.time()))
        transport=Mock(side_effect=exchange_once)
        result=dispatch(self.dsn,key,transport,**args)
        self.assertEqual(result["status"],"completed")
        replay=dispatch(self.dsn,key,transport,**args)
        self.assertEqual(replay["status"],"completed")
        self.assertTrue(replay["replayed"])
        executor.assert_called_once()
        transport.assert_called_once()
        with psycopg.connect(self.dsn) as conn:
            stored=conn.execute("""SELECT advice FROM mentor_assignment_event
                WHERE assignment_id=%s AND phase='completed'""",(key,)).fetchone()[0]
            self.assertFalse(stored["memory_approved"])
            self.assertFalse(stored["commercial_release_authorized"])

    def test_transport_failure_never_redispatches(self):
        _,_,key,args=self.admitted()
        transport=Mock(side_effect=TimeoutError("synthetic lost receipt"))
        self.assertEqual(dispatch(self.dsn,key,transport,**args)["status"],"uncertain")
        self.assertEqual(dispatch(self.dsn,key,transport,**args)["status"],"uncertain")
        transport.assert_called_once()

    def test_denial_and_recheck_never_connect(self):
        _,_,key,args=self.admitted()
        transport=Mock()
        self.assertEqual(dispatch(self.dsn,key,transport,
            reviewer_id=args["reviewer_id"])["status"],"denied")
        with patch("penny.business.mentor_dispatch._still_allowed",return_value=False):
            self.assertEqual(dispatch(self.dsn,key,transport,**args)["status"],"uncertain")
        transport.assert_not_called()
        self.assertEqual(dispatch(self.dsn,key,transport,**args)["status"],"uncertain")
