"""Offline wire protocol and restricted HTTPS client regressions."""
import json
import unittest
from unittest.mock import patch
from uuid import uuid4

from test_mentor_contract import lesson
from penny.business.mentor_contract import route
from penny.business.mentor_wire import (MAX_BYTES, seal_request, open_request,
    seal_response, open_response)
from penny.business.mentor_https import exchange, private_host, PATH

KEY=b"k"*32
NOW=1800000000


class MentorWireTests(unittest.TestCase):
    def setUp(self):
        self.assignment=route(lesson(),available=True)["assignment"]
        self.nonce=str(uuid4())
        self.deadline=NOW+120
        self.packet=seal_request(KEY,self.assignment,self.nonce,self.deadline,now=NOW)
        self.request=open_request(KEY,self.packet,now=NOW)
        self.advice={"assignment_id":self.assignment["assignment_id"],
            "procedure":"Require a fixed array schema.","test_proposal":"Check unseen tasks."}
        self.reply=seal_response(KEY,self.request,self.advice,now=NOW)

    def test_authenticated_roundtrip(self):
        self.assertEqual(self.request["assignment"],self.assignment)
        self.assertEqual(open_response(KEY,self.request,self.reply,now=NOW),self.advice)
        self.assertIsNone(open_request(b"x"*32,self.packet,now=NOW))
        self.assertIsNone(open_response(b"x"*32,self.request,self.reply,now=NOW))
        self.assertIsNone(open_request(KEY,self.reply,now=NOW))
        self.assertIsNone(open_response(KEY,self.request,self.packet,now=NOW))

    def test_tampering_staleness_and_correlation(self):
        body=json.loads(self.reply)
        body["payload"]["response"]["procedure"]="Tampered"
        self.assertIsNone(open_response(KEY,self.request,json.dumps(body).encode(),now=NOW))
        self.assertIsNone(open_response(KEY,self.request,self.reply,now=self.deadline))
        self.assertIsNone(open_request(KEY,self.packet,now=self.deadline))
        self.assertIsNone(open_response(KEY,self.request|{"nonce":str(uuid4())},
                                        self.reply,now=NOW))
        self.assertIsNone(open_response(KEY,self.request|{"deadline":self.deadline+1},
                                        self.reply,now=NOW))
        self.assertIsNone(open_request(KEY,self.packet[:-1]+b',"kind":"request"}',now=NOW))
        self.assertIsNone(open_request(KEY,b"x"*(MAX_BYTES+1),now=NOW))
        with self.assertRaises(ValueError):
            seal_response(KEY,self.request,self.advice|{"memory_approved":True},now=NOW)

    def test_literal_lan_only(self):
        for host in ("192.168.1.2","10.1.2.3","172.16.0.8"):
            self.assertTrue(private_host(host))
        for host in ("localhost","127.0.0.1","8.8.8.8","169.254.1.2",
                     "http://192.168.1.2","192.168.1.2:8443","::1","172.32.0.1"):
            self.assertFalse(private_host(host))

    @patch("penny.business.mentor_https.time.time",return_value=NOW)
    @patch("penny.business.mentor_https.tls_context")
    @patch("penny.business.mentor_https.http.client.HTTPSConnection")
    def test_one_fixed_exchange_and_fail_closed(self,connect,tls,clock):
        connection=connect.return_value
        response=connection.getresponse.return_value
        response.status=200
        response.getheaders.return_value=[("Content-Type","application/json"),
                                          ("Content-Length",str(len(self.reply)))]
        response.read.return_value=self.reply
        args=("192.168.1.2",8443,"test-ca",KEY,self.assignment,self.nonce,self.deadline)
        self.assertEqual(exchange(*args),self.advice)
        self.assertEqual(connection.request.call_args.args,("POST",PATH))
        self.assertEqual(connection.request.call_args.kwargs["body"],self.packet)
        self.assertEqual(connect.call_count,1)
        self.assertEqual(connect.call_args.kwargs["context"],tls.return_value)
        self.assertEqual(response.read.call_args.args,(len(self.reply),))
        connection.close.assert_called_once()
        for status,headers in ((302,[]),(200,[("Content-Type","application/json"),
                ("Content-Length","8193")]),(200,[("Content-Type","application/json"),
                ("Content-Length","10"),("Transfer-Encoding","chunked")]),
                (200,[("Content-Type","application/json"),("Content-Length","10"),
                      ("Content-Length","10")])):
            response.status=status
            response.getheaders.return_value=headers
            before=connect.call_count
            self.assertIsNone(exchange(*args))
            self.assertEqual(connect.call_count,before+1)
        before=connect.call_count
        self.assertIsNone(exchange("8.8.8.8",*args[1:]))
        self.assertEqual(connect.call_count,before)
