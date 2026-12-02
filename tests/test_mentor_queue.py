"""Database-backed mentor lifecycle; all responses and deadlines are synthetic."""
import time
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import unittest
from hashlib import sha256
from uuid import UUID, uuid4

import psycopg
from database_fixture import DSN, DatabaseFixture
import test_sticker_quality_revision as fixture
import test_sticker_workshop as stickers
from test_sticker_schema_recovery import MALFORMED
from penny.business.state import Action, Category, Metric
from penny.business.store import stage
from penny.business.review import advance
from penny.business.sticker_quality_revision import followup_ref, submit_quality_revision
from penny.business.sticker_quality_retry import submit_quality_retry
from penny.business.mentor_queue import admit, reserve
from penny.business.mentor_receipt import record, close_uncertain, mark_uncertain
from penny.business.mentor_queue_state import sweep
from penny.scheduler.storage_db import locked
from penny.runtime.inference import inference_tick


@unittest.skipUnless(DSN,"disposable PostgreSQL not configured")
class MentorQueueTests(DatabaseFixture):
    start = stickers.StickerWorkshopTests.start
    prepare = fixture.QualityRevisionTests.prepare

    def failed_retry(self):
        parent,brain,artifact=self.prepare()
        reviewer=uuid4()
        digest=artifact["content_sha256"]
        with psycopg.connect(self.dsn) as conn:
            source,proof=conn.execute("""SELECT o.id,o.evidence_sha256
                FROM business_opportunity o JOIN workshop_task w
                ON w.opportunity_id=o.id WHERE w.task_id=%s""",(parent,)).fetchone()
        self.assertTrue(advance(self.dsn,source,action=Action.STOP,
            expected_proposal_sha256=proof,evidence_ref="private:stop",
            evidence=b"synthetic stop",reviewer_id=reviewer,confirmed=True))
        evidence=b"synthetic mentor review"
        target=stage(self.dsn,source_ref=followup_ref(parent,digest),
            category=Category.DIGITAL_PRODUCT,title="Mentor review",
            hypothesis="Compare schema failures",metric=Metric.PROTOTYPE_CHECKS_PASSED,
            target=3,duration_seconds=600,additional_cash_cents=0,
            evidence_ref="private:followup",evidence=evidence,reviewer_id=reviewer,
            review_until=int(time.time())+3600).entry_id
        for action in (Action.APPROVE,Action.START):
            self.assertTrue(advance(self.dsn,target,action=action,
                expected_proposal_sha256=sha256(evidence).hexdigest(),
                evidence_ref="private:review",evidence=evidence,reviewer_id=reviewer,
                confirmed=True))
        args=dict(expected_sha256=digest,reviewer_id=reviewer,confirmed=True)
        first=submit_quality_revision(self.dsn,parent,followup_opportunity_id=target,**args)
        self.assertEqual(first.status,"accept")
        brain.generate.return_value=fixture.BAD
        self.assertEqual(inference_tick(self.dsn,brain),"completed")
        retry=submit_quality_retry(self.dsn,parent,target,**args)
        self.assertEqual(retry.status,"accept")
        brain.generate.return_value=MALFORMED
        self.assertEqual(inference_tick(self.dsn,brain),"completed")
        return parent,target,reviewer

    def admitted(self):
        parent,target,reviewer=self.failed_retry()
        args=dict(reviewer_id=reviewer,confirmed=True)
        self.assertEqual(admit(self.dsn,parent,target,reviewer_id=reviewer)["status"],"denied")
        first=admit(self.dsn,parent,target,**args)
        self.assertEqual(first["status"],"queued")
        self.assertTrue(admit(self.dsn,parent,target,**args)["replayed"])
        return parent,target,first["assignment_id"],args

    def test_exact_reservation_and_quarantined_receipt(self):
        parent,target,key,args=self.admitted()
        self.assertEqual(reserve(self.dsn,key,reviewer_id=uuid4(),confirmed=True)["status"],
                         "not_found")
        with psycopg.connect(self.dsn) as conn:
            conn.execute("UPDATE scheduler_control SET paused=true WHERE singleton")
        self.assertEqual(reserve(self.dsn,key,**args)["status"],"blocked")
        with psycopg.connect(self.dsn) as conn:
            conn.execute("UPDATE scheduler_control SET paused=false WHERE singleton")
        sent=reserve(self.dsn,key,**args)
        self.assertEqual(sent["status"],"reserved")
        nonce=UUID(sent["nonce"])
        repeat=reserve(self.dsn,key,**args)
        self.assertTrue(repeat["replayed"])
        self.assertNotIn("assignment",repeat)
        self.assertNotIn("nonce",repeat)
        response=dict(assignment_id=key,procedure="Use an array schema.",
                      test_proposal="Check unseen examples.")
        self.assertEqual(record(self.dsn,key,nonce=uuid4(),response=response,**args)["status"],
                         "not_found")
        self.assertEqual(record(self.dsn,key,nonce=nonce,response=response,**args)["status"],
                         "completed")
        self.assertTrue(record(self.dsn,key,nonce=nonce,response=response,**args)["replayed"])
        self.assertEqual(record(self.dsn,key,nonce=nonce,
            response=response|{"procedure":"Different"},**args)["status"],"receipt_conflict")
        self.assertTrue(admit(self.dsn,parent,target,**args)["replayed"])
        with psycopg.connect(self.dsn) as conn:
            advice=conn.execute("""SELECT advice FROM mentor_assignment_event
                WHERE assignment_id=%s AND phase='completed'""",(key,)).fetchone()[0]
            self.assertFalse(advice["memory_approved"])
            self.assertFalse(advice["commercial_release_authorized"])
            self.assertEqual(conn.execute("SELECT count(*) FROM mentor_assignment_event").fetchone()[0],3)
        with self.assertRaises(psycopg.Error), psycopg.connect(self.dsn) as conn:
            conn.execute("DELETE FROM mentor_assignment_event WHERE assignment_id=%s",(key,))

    def test_lost_receipt_requires_independent_close_and_no_redispatch(self):
        parent,target,key,args=self.admitted()
        sent=reserve(self.dsn,key,**args)
        nonce=UUID(sent["nonce"])
        # Simulate a restarted operator observing a deadline in the future.
        with locked(self.dsn) as (conn,_,now):
            sweep(conn,now+3601)
        self.assertEqual(reserve(self.dsn,key,**args)["status"],"uncertain")
        self.assertTrue(mark_uncertain(self.dsn,key,nonce=nonce,**args)["replayed"])
        response=dict(assignment_id=key,procedure="Use a schema.",test_proposal="Test it.")
        self.assertEqual(record(self.dsn,key,nonce=nonce,response=response,**args)["status"],
                         "uncertain")
        self.assertEqual(close_uncertain(self.dsn,key,nonce=nonce,evidence=b"",**args)["status"],
                         "denied")
        evidence=b"synthetic operator evidence that remote execution ended"
        self.assertEqual(close_uncertain(self.dsn,key,nonce=nonce,evidence=evidence,**args)["status"],
                         "canceled")
        self.assertTrue(close_uncertain(self.dsn,key,nonce=nonce,evidence=evidence,**args)["replayed"])
        self.assertEqual(close_uncertain(self.dsn,key,nonce=nonce,evidence=b"different",**args)["status"],
                         "receipt_conflict")
        self.assertEqual(admit(self.dsn,parent,target,**args)["status"],"canceled")
        self.assertNotIn("assignment",reserve(self.dsn,key,**args))

    def test_concurrent_reservations_emit_one_dispatch(self):
        _,_,key,args=self.admitted()
        start=Barrier(2)
        def attempt():
            start.wait(timeout=5)
            return reserve(self.dsn,key,**args)
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(lambda _: attempt(),range(2)))
        self.assertEqual([r["status"] for r in results],["reserved","reserved"])
        self.assertEqual(sum("assignment" in r for r in results),1)
        self.assertEqual(sum("nonce" in r for r in results),1)

    def test_expired_unsent_assignment_never_dispatches(self):
        _,_,key,args=self.admitted()
        with locked(self.dsn) as (conn,_,now):
            sweep(conn,now+3601)
        result=reserve(self.dsn,key,**args)
        self.assertEqual(result["status"],"canceled")
        self.assertNotIn("assignment",result)
