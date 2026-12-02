"""Permitted controller cannot extend, replace or reuse revoked authority."""
import unittest
from uuid import uuid4
from unittest.mock import patch

import psycopg
from database_fixture import DSN, DatabaseFixture
import test_sticker_quality_revision as fixture
import test_sticker_workshop as stickers
from penny.business.sticker_cycle_authority import arm, revoke
from penny.business.sticker_cycle import permitted_tick
from penny.business.sticker_quality_revision import submit_quality_revision
from penny.business.sticker_quality_retry import submit_quality_retry
from penny.business.sticker_workshop import render_private
from penny.runtime.inference import inference_tick


@unittest.skipUnless(DSN,"disposable PostgreSQL not configured")
class CycleAuthorityTests(DatabaseFixture):
    start = stickers.StickerWorkshopTests.start
    prepare = fixture.QualityRevisionTests.prepare

    def setup_permit(self):
        parent,brain,art = self.prepare()
        with psycopg.connect(self.dsn) as conn:
            target = conn.execute("SELECT opportunity_id FROM workshop_task WHERE task_id=%s",
                                  (parent,)).fetchone()[0]
        args = dict(digest=art["content_sha256"],reviewer=uuid4(),seconds=300,
                    confirmed=True)
        self.assertIsNone(arm(self.dsn,parent,target,**(args|{"confirmed":False})))
        permit = arm(self.dsn,parent,target,**args)
        self.assertIsNotNone(permit)
        self.assertIsNone(arm(self.dsn,parent,target,**args))
        return brain,permit,args

    def test_revocation_before_admission_and_stale_nonce(self):
        _,permit,args = self.setup_permit()
        self.assertTrue(revoke(self.dsn,permit.permit_id,confirmed=True))
        self.assertEqual(permitted_tick(self.dsn,permit)["status"],"permit_required")
        newer = arm(self.dsn,permit.parent,permit.target,**args)
        self.assertIsNotNone(newer)
        self.assertFalse(revoke(self.dsn,permit.permit_id,confirmed=True))
        self.assertEqual(submit_quality_revision(self.dsn,permit.parent,
            expected_sha256=permit.digest,reviewer_id=permit.reviewer,
            followup_opportunity_id=permit.target,confirmed=True,permit=permit).status,
            "permit_required")
        self.assertEqual(permitted_tick(self.dsn,newer)["status"],"redesign_queued")

    def test_revocation_between_snapshot_and_render(self):
        brain,permit,_ = self.setup_permit()
        work = permitted_tick(self.dsn,permit)
        self.assertEqual(work["status"],"redesign_queued")
        brain.generate.return_value = fixture.NEW
        self.assertEqual(inference_tick(self.dsn,brain),"completed")

        def revoke_then_render(dsn,task_id,**kwargs):
            self.assertTrue(revoke(dsn,permit.permit_id,confirmed=True))
            return render_private(dsn,task_id,**kwargs)

        with patch("penny.business.sticker_cycle.render_private",side_effect=revoke_then_render):
            self.assertEqual(permitted_tick(self.dsn,permit)["status"],"permit_required")
        with psycopg.connect(self.dsn) as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM workshop_sticker_artifact").fetchone()[0],1)

    def test_expiry_blocks_correction(self):
        brain,permit,_ = self.setup_permit()
        self.assertEqual(permitted_tick(self.dsn,permit)["status"],"redesign_queued")
        brain.generate.return_value = fixture.BAD
        self.assertEqual(inference_tick(self.dsn,brain),"completed")
        with psycopg.connect(self.dsn) as conn:
            conn.execute("""UPDATE sticker_cycle_permit SET
                issued_at=extract(epoch FROM now())::bigint-100,
                expires_at=extract(epoch FROM now())::bigint-1""")
        self.assertEqual(permitted_tick(self.dsn,permit)["status"],"permit_required")
        self.assertEqual(submit_quality_retry(self.dsn,permit.parent,permit.target,
            expected_sha256=permit.digest,reviewer_id=permit.reviewer,
            confirmed=True,permit=permit).status,"permit_required")
        with psycopg.connect(self.dsn) as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM workshop_task").fetchone()[0],2)

    def test_permitted_cycle_reaches_review(self):
        brain,permit,_ = self.setup_permit()
        self.assertEqual(permitted_tick(self.dsn,permit)["status"],"redesign_queued")
        brain.generate.return_value = fixture.BAD
        self.assertEqual(inference_tick(self.dsn,brain),"completed")
        self.assertEqual(permitted_tick(self.dsn,permit)["status"],"correction_queued")
        brain.generate.return_value = fixture.NEW
        self.assertEqual(inference_tick(self.dsn,brain),"completed")
        outcome = permitted_tick(self.dsn,permit)
        self.assertEqual(outcome["status"],"awaiting_quality_review")
        self.assertFalse(outcome["commercial_release_authorized"])
        self.assertEqual(outcome,permitted_tick(self.dsn,permit))
