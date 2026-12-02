"""CEO choice, durable delegation, and private shop execution regression."""
import json
import unittest
from uuid import uuid4

import psycopg
from database_fixture import DSN, DatabaseFixture
import test_shop_edit as fixture
import test_sticker_workshop as stickers
from penny.business.ceo_plan import request_plan, parse_choice
from penny.business.ceo_dispatch import dispatch_plan
from penny.business.shop_edit_authority import arm, revoke
from penny.business.shop_edit_apply import apply_edit
from penny.runtime.inference import inference_tick


class ChoiceTests(unittest.TestCase):
    def test_only_offered_options(self):
        self.assertEqual(parse_choice('{"choice":1,"reason":"Improve listing"}',1)["choice"],1)
        for raw in ('{"choice":true,"reason":"x"}','{"choice":2,"reason":"x"}',
                    '{"choice":0,"reason":"x","spend":1}',
                    '{"choice":0,"choice":1,"reason":"x"}'):
            self.assertIsNone(parse_choice(raw,1))


@unittest.skipUnless(DSN,"disposable PostgreSQL not configured")
class CEOPlanTests(DatabaseFixture):
    start=stickers.StickerWorkshopTests.start
    prepare=fixture.ShopEditTests.prepare

    def decide(self, choice):
        task,brain=self.prepare()
        reviewer=uuid4()
        with psycopg.connect(self.dsn) as conn:
            conn.execute("UPDATE scheduler_control SET rest_enabled=false")
        self.assertEqual(request_plan(self.dsn,reviewer_id=reviewer,confirmed=True).status,
                         "no_authorized_work")
        self.assertTrue(arm(self.dsn,task,reviewer,seconds=3600,confirmed=True))
        plan=request_plan(self.dsn,reviewer_id=reviewer,confirmed=True)
        self.assertEqual(plan.status,"accept")
        self.assertEqual(request_plan(self.dsn,reviewer_id=reviewer,confirmed=True).status,
                         "hour_already_requested")
        brain.generate.return_value=json.dumps({"choice":choice,"reason":"Prioritize original work"})
        self.assertEqual(inference_tick(self.dsn,brain),"completed")
        return task,reviewer,plan.task_id,brain

    def test_decide_delegate_and_apply(self):
        task,reviewer,plan,brain=self.decide(1)
        delegated=dispatch_plan(self.dsn,plan,confirmed=True)
        self.assertEqual(delegated.status,"accept")
        replay=dispatch_plan(self.dsn,plan,confirmed=True)
        self.assertTrue(replay.replayed)
        self.assertEqual(replay.task_id,delegated.task_id)
        brain.generate.return_value=fixture.EDIT
        self.assertEqual(inference_tick(self.dsn,brain),"completed")
        self.assertEqual(apply_edit(self.dsn,delegated.task_id)["status"],"saved_private_draft")
        with psycopg.connect(self.dsn) as conn:
            for table,n in (("ceo_plan_dispatch",1),("shop_edit_task",1),
                            ("sticker_listing_version",1),("vault_entry",0)):
                self.assertEqual(conn.execute("SELECT count(*) FROM "+table).fetchone()[0],n)

    def test_replaced_permit_refuses_old_decision(self):
        task,reviewer,plan,_=self.decide(1)
        self.assertTrue(revoke(self.dsn,task,confirmed=True))
        self.assertTrue(arm(self.dsn,task,reviewer,seconds=3600,confirmed=True))
        self.assertEqual(dispatch_plan(self.dsn,plan,confirmed=True).status,"stale_option")
        with psycopg.connect(self.dsn) as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM shop_edit_task").fetchone()[0],0)

    def test_hold_does_not_create_work(self):
        _,_,plan,_=self.decide(0)
        self.assertEqual(dispatch_plan(self.dsn,plan,confirmed=True).status,"held")
        self.assertTrue(dispatch_plan(self.dsn,plan,confirmed=True).replayed)
        with psycopg.connect(self.dsn) as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM shop_edit_task").fetchone()[0],0)
