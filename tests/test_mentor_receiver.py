"""Receiver durability and concurrency tests; no network or agent required."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
import unittest
from uuid import uuid4

from test_mentor_contract import lesson
from penny.business.mentor_contract import route
from penny.business.mentor_wire import seal_request, open_request, open_response
from penny.business.mentor_receiver_store import initialize, DB_NAME, transaction
from penny.business.mentor_receiver import receive, finish, recover_expired, close_uncertain

KEY=b"k"*32
NOW=1800000000


class MentorReceiverTests(unittest.TestCase):
    def setUp(self):
        self.temp=TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory=Path(self.temp.name)
        initialize(self.directory,confirmed=True)
        self.assignment=route(lesson(),available=True)["assignment"]
        self.nonce=str(uuid4())
        self.deadline=NOW+120
        self.packet=seal_request(KEY,self.assignment,self.nonce,self.deadline,now=NOW)
        self.response={"assignment_id":self.assignment["assignment_id"],
            "procedure":"Use a fixed array schema.","test_proposal":"Check unseen tasks."}

    def receive(self,packet=None,now=NOW):
        return receive(self.directory,KEY,self.packet if packet is None else packet,now=now)

    def finish(self,response=None,now=NOW):
        return finish(self.directory,KEY,self.packet,
                      self.response if response is None else response,now=now)

    def test_persistent_response_and_exact_replay(self):
        accepted=self.receive()
        self.assertEqual(accepted["status"],"accepted")
        self.assertEqual(self.receive(),{"status":"reserved"})
        completed=self.finish()
        self.assertEqual(completed["status"],"completed")
        request=open_request(KEY,self.packet,now=NOW)
        self.assertEqual(open_response(KEY,request,completed["reply"],now=NOW),self.response)
        # Each call opens a fresh connection, including after a simulated restart.
        self.assertEqual(self.receive(),completed)
        self.assertEqual(self.finish(),completed)
        self.assertEqual(self.finish(self.response|{"procedure":"Different"}),
                         {"status":"conflict"})
        self.assertEqual(self.receive(now=self.deadline),{"status":"rejected"})
        with self.assertRaises(FileExistsError):
            initialize(self.directory,confirmed=True)

    def test_single_active_and_nonce_conflicts(self):
        self.assertEqual(self.receive()["status"],"accepted")
        other=route(lesson(),available=True)["assignment"]
        packet=seal_request(KEY,other,self.nonce,self.deadline,now=NOW)
        self.assertEqual(self.receive(packet),{"status":"conflict"})
        packet=seal_request(KEY,self.assignment,str(uuid4()),self.deadline,now=NOW)
        self.assertEqual(self.receive(packet),{"status":"conflict"})
        packet=seal_request(KEY,other,str(uuid4()),self.deadline,now=NOW)
        self.assertEqual(self.receive(packet),{"status":"busy"})
        self.assertEqual(self.finish()["status"],"completed")
        self.assertEqual(self.receive(packet)["status"],"accepted")

    def test_racing_duplicate_requests_execute_once(self):
        barrier=Barrier(2)
        def attempt():
            barrier.wait(timeout=5)
            return self.receive()
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(lambda _: attempt(),range(2)))
        self.assertEqual(sorted(r["status"] for r in results),["accepted","reserved"])
        self.assertEqual(sum("request" in r for r in results),1)

    def test_uncertain_reservation_remains_held(self):
        self.assertEqual(self.receive()["status"],"accepted")
        self.assertEqual(recover_expired(self.directory,now=self.deadline),1)
        self.assertEqual(recover_expired(self.directory,now=self.deadline),0)
        self.assertEqual(self.finish(now=self.deadline),{"status":"rejected"})
        other=route(lesson(),available=True)["assignment"]
        packet=seal_request(KEY,other,str(uuid4()),self.deadline+120,now=self.deadline)
        self.assertEqual(self.receive(packet,now=self.deadline),{"status":"busy"})
        with transaction(self.directory) as conn:
            self.assertEqual(conn.execute("SELECT phase FROM assignment").fetchone()[0],"uncertain")

    def test_invalid_response_cannot_release_slot(self):
        self.assertEqual(self.receive()["status"],"accepted")
        self.assertEqual(self.finish(self.response|{"memory_approved":True}),{"status":"uncertain"})
        self.assertEqual(self.finish(),{"status":"uncertain"})
        self.assertEqual(self.receive(),{"status":"uncertain"})

    def test_missing_or_unsafe_storage_fails_closed(self):
        path=self.directory/DB_NAME
        path.chmod(0o644)
        self.assertEqual(self.receive(),{"status":"unavailable"})
        path.chmod(0o600)
        path.unlink()
        self.assertEqual(self.receive(),{"status":"unavailable"})
        self.assertFalse(path.exists())
        self.assertEqual(receive(self.directory,b"x"*32,self.packet,now=NOW),
                         {"status":"rejected"})


    def test_evidence_closure_never_reopens_assignment(self):
        self.assertEqual(self.receive()["status"],"accepted")
        assignment=self.assignment["assignment_id"]
        args=(self.directory,assignment,self.nonce,b"synthetic stopped execution")
        self.assertEqual(close_uncertain(*args),{"status":"denied"})
        self.assertEqual(close_uncertain(*args,confirmed=True),{"status":"reserved"})
        self.assertEqual(recover_expired(self.directory,now=self.deadline),1)
        self.assertEqual(close_uncertain(*args,confirmed=True),{"status":"closed"})
        self.assertEqual(close_uncertain(*args,confirmed=True),{"status":"closed"})
        self.assertEqual(close_uncertain(*args[:3],b"different",confirmed=True),
                         {"status":"conflict"})
        # Simulated earlier clock: even a still-valid replay cannot reopen the row.
        self.assertEqual(self.receive(),{"status":"closed"})
        self.assertEqual(self.finish(),{"status":"closed"})
        other=route(lesson(),available=True)["assignment"]
        packet=seal_request(KEY,other,str(uuid4()),self.deadline+120,now=self.deadline)
        self.assertEqual(self.receive(packet,now=self.deadline)["status"],"accepted")
