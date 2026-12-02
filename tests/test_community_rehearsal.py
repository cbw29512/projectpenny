"""Browser -> cloud suggestion -> real local receipt -> Maker review rehearsal.

Both databases are disposable. Only HTTPS transport is substituted; no live
hosting or model invocation is required to prove the intake contract.
"""
import json
from uuid import UUID, uuid4
from pathlib import Path
from unittest.mock import patch

import psycopg

from database_fixture import DSN, DatabaseFixture
from penny.community.worker import run_community_once
from penny.community.suggestion_queue import pending_suggestions
from penny.community.review import review_suggestion
from penny.community.suggestion_state import Verdict

import os
import subprocess
import sys
import unittest
from cloud_role_fixture import CloudRoleFixture
from penny.bridge.transport import BridgeClient
from test_conversation_rehearsal import Response

RUNNER=Path(__file__).parent/"web"/"community_rehearsal.mjs"


@unittest.skipUnless(DSN,"disposable PostgreSQL not configured")
class CommunityRehearsal(DatabaseFixture):
    def setUp(self):
        super().setUp()
        self.cloud=CloudRoleFixture()
        self.addCleanup(self.cloud.doCleanups)
        self.cloud.setUp()
        self.cloud.call("owner","UPDATE community_mailbox_control SET enabled=true RETURNING enabled")
        self.member=uuid4()
        self.key=str(uuid4())
        self.text="Make a collection of original coding humor stickers."
        self.client=BridgeClient("fixture.netlify.app",b"b"*32)
        self.network=[]
        with psycopg.connect(self.dsn) as conn:
            conn.execute("UPDATE community_bridge_control SET enabled=true")
            conn.execute("INSERT INTO bridge_member VALUES (%s,%s,true)",(self.cloud.a,self.member))

    def node(self,value):
        env=os.environ|{"PENNY_REHEARSAL_SUFFIX":self.cloud.schema.removeprefix("mailbox_"),
                        "PENNY_REHEARSAL_PYTHON":sys.executable}
        result=subprocess.run(["node",str(RUNNER)],input=json.dumps(value),text=True,
                              capture_output=True,env=env,timeout=20,check=True)
        return json.loads(result.stdout)

    def browser(self):
        return self.node(dict(action="browser",owner=str(self.cloud.a),
                              key=self.key,text=self.text))

    def transport(self,*args,**kwargs):
        test=self
        class Connection:
            def request(self,method,path,body,headers):
                test.assertEqual(method,"POST")
                test.network.append(path)
                self.response=Response(test.node(dict(action="bridge",path=path,
                    body=body.decode("utf-8"),headers=headers)))
            def getresponse(self):
                return self.response
            def close(self):
                pass
        return Connection()

    def test_browser_delivery_is_durable_and_reviewed_not_executed(self):
        first=self.browser()
        self.assertEqual(first["submitted"]["status"],"accepted")
        self.assertFalse(first["cleared"]["signedIn"])
        cloud_id=UUID(first["submitted"]["id"])
        self.assertEqual(self.browser()["submitted"]["id"],str(cloud_id))
        with patch("penny.bridge.transport.PublicHTTPSConnection",side_effect=self.transport):
            self.assertEqual(run_community_once(self.dsn,self.client).status,"acknowledged")
            # Durable cooldown prevents a second claim on a restart.
            self.assertEqual(run_community_once(self.dsn,self.client).status,"paused")
        self.assertEqual(self.network,["/api/v1/bridge/community/claim",
                                       "/api/v1/bridge/community/ack"])
        self.assertEqual(self.cloud.call("owner","SELECT count(*) FROM community_mailbox_suggestion WHERE id=%s AND delivered_at IS NOT NULL",cloud_id),[(1,)])
        with psycopg.connect(self.dsn) as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM community_bridge_ack WHERE cloud_id=%s",(cloud_id,)).fetchone()[0],1)
            self.assertEqual(conn.execute("SELECT count(*) FROM community_bridge_receipt").fetchone()[0],1)
            self.assertEqual(conn.execute("SELECT count(*) FROM community_suggestion").fetchone()[0],1)
        items=pending_suggestions(self.dsn)
        self.assertEqual(len(items),1)
        item=items[0]
        self.assertEqual(item["body"],self.text)
        self.assertTrue(item["integrity_ok"])
        self.assertTrue(review_suggestion(self.dsn,UUID(item["suggestion_id"]),
            expected_sha256=item["body_sha256"],verdict=Verdict.ELIGIBLE,
            reason="mission_fit",reviewer_id=uuid4()))
        self.assertEqual(pending_suggestions(self.dsn),())
        with psycopg.connect(self.dsn) as conn:
            self.assertEqual(conn.execute("SELECT verdict FROM community_suggestion_review").fetchone()[0],"eligible")
            self.assertEqual(conn.execute("SELECT count(*) FROM work_task").fetchone()[0],0)
