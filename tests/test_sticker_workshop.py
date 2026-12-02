"""Both completion routes quarantine sticker results; rendering is local-only."""
import json
import time
import unittest
from hashlib import sha256
from unittest.mock import Mock
from uuid import uuid4
import psycopg
from database_fixture import DSN,DatabaseFixture
from penny.business.store import stage
from penny.business.state import Action,Category,Metric
from penny.business.review import advance
from penny.business.sticker_workshop import submit_stickers,render_private
from penny.business.workshop_intake import read_artifact
from penny.runtime.inference import inference_tick
from penny.scheduler.worker import run_once,WorkerResult

RAW=json.dumps(dict(title="Tiny wins",stickers=[dict(lines=["Tiny wins"],palette="ink")]))


@unittest.skipUnless(DSN,"disposable PostgreSQL not configured")
class StickerWorkshopTests(DatabaseFixture):
    def start(self):
        reviewer=uuid4()
        evidence=b"synthetic sticker experiment"
        q=stage(self.dsn,source_ref="stickers",category=Category.DIGITAL_PRODUCT,
            title="Sticker sheet",hypothesis="Validate original designs",
            metric=Metric.PROTOTYPE_CHECKS_PASSED,target=3,duration_seconds=600,
            additional_cash_cents=0,evidence_ref="private:test",evidence=evidence,
            reviewer_id=reviewer,review_until=int(time.time())+3600).entry_id
        for action in (Action.APPROVE,Action.START):
            self.assertTrue(advance(self.dsn,q,action=action,
                expected_proposal_sha256=sha256(evidence).hexdigest(),evidence_ref="private:review",
                evidence=evidence,reviewer_id=reviewer,confirmed=True))
        self.assertEqual(submit_stickers(self.dsn,q,key="one",reviewer_id=reviewer).status,"denied")
        r=submit_stickers(self.dsn,q,key="one",reviewer_id=reviewer,confirmed=True)
        self.assertEqual(r.status,"accept")
        self.assertTrue(submit_stickers(self.dsn,q,key="one",reviewer_id=reviewer,confirmed=True).replayed)
        return r.task_id

    def verify(self,task):
        self.assertIsNone(render_private(self.dsn,task))
        data=render_private(self.dsn,task,confirmed=True)
        self.assertIn("PENNY",data["content"])
        self.assertFalse(data["commercial_release_authorized"])
        self.assertEqual(data["content_sha256"],sha256(data["content"].encode()).hexdigest())
        self.assertTrue(render_private(self.dsn,task,confirmed=True)["replayed"])
        self.assertEqual(read_artifact(self.dsn,task)["status"],"not_staged")

    def test_legacy(self):
        task=self.start()
        brain=Mock()
        brain.generate.return_value=RAW
        self.assertEqual(run_once(self.store,brain),WorkerResult.COMPLETED)
        self.verify(task)

    def test_scoped(self):
        task=self.start()
        with psycopg.connect(self.dsn) as conn:
            conn.execute("UPDATE inference_runtime SET enabled=true")
        brain=Mock()
        brain.generate.return_value=RAW
        self.assertEqual(inference_tick(self.dsn,brain),"completed")
        self.verify(task)

    def test_invalid_output(self):
        task=self.start()
        brain=Mock()
        brain.generate.return_value="{}"
        self.assertEqual(run_once(self.store,brain),WorkerResult.COMPLETED)
        self.assertIsNone(render_private(self.dsn,task,confirmed=True))
