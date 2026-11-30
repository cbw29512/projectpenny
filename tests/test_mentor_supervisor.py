"""Supervised transport tests: no real credentials or network access."""
import json
import subprocess
import unittest
from unittest.mock import patch
from uuid import uuid4

from test_mentor_contract import lesson
from penny.business.mentor_contract import route
from penny.business.mentor_supervisor import Endpoint, supervised

NOW=1800000000


class MentorSupervisorTests(unittest.TestCase):
    def setUp(self):
        self.assignment=route(lesson(),available=True)["assignment"]
        self.nonce=str(uuid4())
        self.endpoint=Endpoint("192.168.1.2",8443,"fixture CA",b"k"*32)
        self.reply={"assignment_id":self.assignment["assignment_id"],
                    "procedure":"Synthetic schema.","test_proposal":"Synthetic test."}

    @patch("penny.business.mentor_supervisor.time.time",return_value=NOW)
    @patch("penny.business.mentor_supervisor.tls_context")
    @patch("penny.business.mentor_supervisor.subprocess.run")
    def test_bounded_child_and_private_input(self,run,tls,clock):
        run.return_value.stdout=json.dumps(self.reply).encode()
        args=(self.endpoint,self.assignment,self.nonce,NOW+20)
        self.assertEqual(supervised(*args,budget=45),self.reply)
        call=run.call_args
        self.assertEqual(call.args[0][-2:],["-m","penny.business.mentor_transport_child"])
        self.assertEqual(call.kwargs["timeout"],20)
        self.assertEqual(set(call.kwargs["env"]),{"PATH","LC_ALL"})
        self.assertNotIn("key",repr(self.endpoint).split("ca_pem")[0])
        wire=json.loads(call.kwargs["input"])
        self.assertEqual(wire["nonce"],self.nonce)
        self.assertEqual(wire["timeout"],20)
        self.assertNotIn("dsn",wire)
        self.assertNotIn(self.endpoint.key.hex(),str(call.args))
        run.side_effect=subprocess.TimeoutExpired("fixture",20)
        self.assertIsNone(supervised(*args))
        self.assertEqual(run.call_count,2)

    @patch("penny.business.mentor_supervisor.time.time",return_value=NOW)
    @patch("penny.business.mentor_supervisor.tls_context")
    @patch("penny.business.mentor_supervisor.subprocess.run")
    def test_bad_reply_and_invalid_profile_fail_closed(self,run,tls,clock):
        args=(self.endpoint,self.assignment,self.nonce,NOW+20)
        run.return_value.stdout=json.dumps(self.reply|{"memory_approved":True}).encode()
        self.assertIsNone(supervised(*args))
        run.return_value.stdout=b"x"*8193
        self.assertIsNone(supervised(*args))
        before=run.call_count
        self.assertIsNone(supervised(Endpoint("8.8.8.8",8443,"fixture CA",b"k"*32),*args[1:]))
        self.assertIsNone(supervised(*args,budget=0))
        self.assertIsNone(supervised(self.endpoint,self.assignment,self.nonce,NOW))
        self.assertEqual(run.call_count,before)
