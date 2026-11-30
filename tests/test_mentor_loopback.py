"""Real ephemeral loopback TLS rehearsal, with synthetic advice only."""
import http.client
from http.server import HTTPServer
from pathlib import Path
import shutil
import ssl
import subprocess
from tempfile import TemporaryDirectory
from threading import Thread
import time
import unittest
from unittest.mock import Mock, patch
from uuid import uuid4

from test_mentor_contract import lesson
from penny.business.mentor_contract import route
from penny.business.mentor_https import exchange, tls_context, PATH
from penny.business.mentor_receiver_http import handler_for
from penny.business.mentor_receiver_store import initialize
from penny.business.mentor_wire import seal_request

KEY=b"k"*32


@unittest.skipUnless(shutil.which("openssl"),"ephemeral TLS fixture requires openssl")
class MentorLoopbackTests(unittest.TestCase):
    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root=Path(temp.name)
        cert,key=root/"cert.pem",root/"key.pem"
        subprocess.run(["openssl","req","-x509","-newkey","rsa:2048","-nodes",
            "-keyout",str(key),"-out",str(cert),"-days","1",
            "-subj","/CN=mentor-test","-addext","subjectAltName=IP:127.0.0.1"],
            check=True,capture_output=True,timeout=20)
        self.ca=cert.read_text()
        initialize(root,confirmed=True)
        self.assignment=route(lesson(),available=True)["assignment"]
        self.nonce=str(uuid4())
        self.deadline=int(time.time())+120
        self.advice={"assignment_id":self.assignment["assignment_id"],
            "procedure":"Synthetic schema.","test_proposal":"Synthetic benchmark."}
        self.executor=Mock(return_value=self.advice)
        server=HTTPServer(("127.0.0.1",0),handler_for(root,KEY,self.executor,peer="127.0.0.1"))
        self.addCleanup(server.server_close)
        context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.minimum_version=ssl.TLSVersion.TLSv1_2
        context.load_cert_chain(cert,key)
        server.socket=context.wrap_socket(server.socket,server_side=True)
        self.port=server.server_port
        thread=Thread(target=server.serve_forever,daemon=True)
        thread.start()
        self.addCleanup(thread.join,5)
        self.addCleanup(server.shutdown)

    def test_real_tls_round_trip_and_duplicate_replay(self):
        # Production client disallows loopback; only this fixture bypasses that rule.
        with patch("penny.business.mentor_https.private_host",return_value=True):
            args=("127.0.0.1",self.port,self.ca,KEY,self.assignment,self.nonce,self.deadline)
            self.assertEqual(exchange(*args),self.advice)
            self.assertEqual(exchange(*args),self.advice)
        self.executor.assert_called_once_with(self.assignment,self.deadline)

    def test_certificate_hostname_and_authentication_rejection(self):
        with patch("penny.business.mentor_https.private_host",return_value=True):
            args=(self.port,self.ca,KEY,self.assignment,self.nonce,self.deadline)
            # Certificate contains an IP SAN, not a localhost DNS name.
            self.assertIsNone(exchange("localhost",*args))
            self.assertIsNone(exchange("127.0.0.1",self.port,self.ca,b"x"*32,
                self.assignment,self.nonce,self.deadline))
        self.executor.assert_not_called()

    def test_wrong_route_and_oversized_body(self):
        packet=seal_request(KEY,self.assignment,self.nonce,self.deadline,now=int(time.time()))
        conn=http.client.HTTPSConnection("127.0.0.1",self.port,context=tls_context(self.ca),timeout=5)
        try:
            conn.request("POST","/other",body=packet,headers={"Content-Type":"application/json"})
            response=conn.getresponse()
            self.assertEqual(response.status,404)
            response.read()
            conn.request("POST",PATH,body=b"x"*8193,headers={"Content-Type":"application/json"})
            response=conn.getresponse()
            self.assertEqual(response.status,400)
            response.read()
        finally:
            conn.close()
        self.executor.assert_not_called()
