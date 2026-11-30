"""Prevent cosmetic changes from repeating a measured unsuccessful hypothesis."""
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
from penny.business.followup import plan_followup
from penny.business.followup_repeat import inspect,missed_hypothesis_locked
from penny.business.draft_parse import parse_draft
from penny.business.promote import promote
from penny.runtime.inference import inference_tick
from penny.scheduler.storage_db import locked


@unittest.skipUnless(DSN,"disposable PostgreSQL not configured")
class FollowupRepeatTests(DatabaseFixture):
    def opportunity(self,source,*,outcome="missed",hypothesis="Test legibility"):
        reviewer=uuid4()
        evidence=b"synthetic initial experiment"
        root=stage(self.dsn,source_ref=source,category=Category.DIGITAL_PRODUCT,
            title="Sticker experiment",hypothesis=hypothesis,
            metric=Metric.PROTOTYPE_CHECKS_PASSED,target=5,duration_seconds=600,
            additional_cash_cents=0,evidence_ref="private:trial",evidence=evidence,
            reviewer_id=reviewer,review_until=int(time.time())+3600).entry_id
        args=dict(expected_proposal_sha256=sha256(evidence).hexdigest(),
            evidence_ref="private:review",evidence=evidence,reviewer_id=reviewer,
            confirmed=True)
        for action in (Action.APPROVE,Action.START):
            self.assertTrue(advance(self.dsn,root,action=action,**args))
        if outcome=="stopped":
            self.assertTrue(advance(self.dsn,root,action=Action.STOP,**args))
        else:
            with psycopg.connect(self.dsn) as conn:
                started=conn.execute("""SELECT recorded_at FROM business_experiment_event
                    WHERE opportunity_id=%s AND action='started'""",(root,)).fetchone()[0]
            self.assertTrue(advance(self.dsn,root,action=Action.MEASURE,
                observed_at=started,measured_count=3 if outcome=="missed" else 5,**args))
        return root,reviewer

    def raw(self,hypothesis="  TEST   legibility  "):
        return json.dumps(dict(category="digital_product",title="Renamed sticker test",
            hypothesis=hypothesis,metric="prototype_checks_passed",target=2,
            duration_seconds=120,additional_cash_cents=0))

    def test_cosmetic_change_cannot_promote_measured_miss(self):
        root,reviewer=self.opportunity("failed-family")
        with psycopg.connect(self.dsn) as conn:
            conn.execute("UPDATE inference_runtime SET enabled=true")
        follow=plan_followup(self.dsn,root,reviewer_id=reviewer,confirmed=True)
        self.assertEqual(follow.status,"accept")
        raw=self.raw()
        brain=Mock()
        brain.generate.return_value=raw
        self.assertEqual(inference_tick(self.dsn,brain),"completed")
        digest=sha256(raw.encode()).hexdigest()
        view=inspect(self.dsn,follow.task_id,reviewer_id=reviewer,
                     expected_result_sha256=digest)
        self.assertEqual(view["status"],"unchanged_failed_hypothesis")
        self.assertEqual(view["matched_opportunity_id"],str(root))
        self.assertEqual((view["measured_count"],view["target"]),(3,5))
        self.assertFalse(view["promotion_authorized"])
        self.assertIsNone(inspect(self.dsn,follow.task_id,reviewer_id=uuid4(),
                                  expected_result_sha256=digest))
        self.assertIsNone(promote(self.dsn,follow.task_id,expected_result_sha256=digest,
            evidence_ref="private:new-review",evidence=b"synthetic different evidence",
            reviewer_id=reviewer,review_until=int(time.time())+3600,confirmed=True))
        with psycopg.connect(self.dsn) as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM business_opportunity").fetchone()[0],1)
            self.assertEqual(conn.execute("SELECT count(*) FROM business_draft_promotion").fetchone()[0],0)

    def test_only_matching_family_measured_miss_is_blocked(self):
        failed,_=self.opportunity("missed")
        passed,_=self.opportunity("passed",outcome="passed")
        stopped,_=self.opportunity("stopped",outcome="stopped")
        draft=parse_draft(self.raw())
        changed=parse_draft(self.raw("Increase contrast and test readability"))
        with locked(self.dsn) as (conn,_,now):
            self.assertEqual(missed_hypothesis_locked(conn,failed,draft)["opportunity_id"],failed)
            self.assertIsNone(missed_hypothesis_locked(conn,failed,changed))
            self.assertIsNone(missed_hypothesis_locked(conn,passed,draft))
            self.assertIsNone(missed_hypothesis_locked(conn,stopped,draft))
