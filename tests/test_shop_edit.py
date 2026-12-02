"""Exercise private model decisions with real queue and transactional application."""
import json
import unittest
from uuid import uuid4
from unittest.mock import Mock

import psycopg
from database_fixture import DSN, DatabaseFixture
import test_sticker_workshop as fixture
from penny.business.sticker_workshop import render_private
from penny.business.shop_edit_authority import arm, revoke
from penny.business.shop_edit_admission import request_edit
from penny.business.shop_edit_apply import apply_edit, parse_edit
from penny.business.sticker_listing import save_draft
from penny.business.shop_observation import observe
from penny.runtime.inference import inference_tick
from penny.scheduler.worker import run_once, WorkerResult

EDIT = json.dumps(dict(title="Tiny victories", description="Small wins. Big ambition.",
                       featured=True, display_order=1))


class EditParserTests(unittest.TestCase):
    def test_reject_extra_fields_and_types(self):
        self.assertIsNotNone(parse_edit(EDIT))
        for raw in ('{}', '{"title":"one","title":"two"}', EDIT[:-1]+',"price":1}',
                    EDIT.replace("true", "1"), EDIT.replace('"display_order": 1',
                    '"display_order": true')):
            self.assertIsNone(parse_edit(raw))


@unittest.skipUnless(DSN, "disposable PostgreSQL not configured")
class ShopEditTests(DatabaseFixture):
    start = fixture.StickerWorkshopTests.start

    def prepare(self):
        task = self.start()
        brain = Mock()
        brain.generate.return_value = fixture.RAW
        self.assertEqual(run_once(self.store, brain), WorkerResult.COMPLETED)
        self.assertIsNotNone(render_private(self.dsn, task, confirmed=True))
        with psycopg.connect(self.dsn) as conn:
            conn.execute("UPDATE inference_runtime SET enabled=true")
        return task, brain

    def generate(self):
        task, brain = self.prepare()
        reviewer = uuid4()
        self.assertEqual(request_edit(self.dsn, task).status, "permit_required")
        self.assertTrue(arm(self.dsn, task, reviewer, seconds=3600, confirmed=True))
        r = request_edit(self.dsn, task)
        self.assertEqual(r.status, "accept")
        self.assertEqual(request_edit(self.dsn, task).status, "busy")
        brain.generate.return_value = EDIT
        self.assertEqual(inference_tick(self.dsn, brain), "completed")
        return task, reviewer, r.task_id

    def test_model_edits_private_listing_only(self):
        task, _, work = self.generate()
        result = apply_edit(self.dsn, work)
        self.assertEqual(result["status"], "saved_private_draft")
        self.assertFalse(result["public_release_authorized"])
        self.assertTrue(apply_edit(self.dsn, work)["replayed"])
        self.assertEqual(request_edit(self.dsn, task).status, "hourly_limit")
        self.assertEqual(observe(self.dsn)["collections"][0]["listing_draft"]["title"],
                         "Tiny victories")
        with psycopg.connect(self.dsn) as conn:
            for table, expected in (("sticker_listing_version",1),("shop_edit_applied",1),
                                    ("business_product",0),("vault_entry",0)):
                self.assertEqual(conn.execute("SELECT count(*) FROM "+table).fetchone()[0],
                                 expected)

    def test_unchanged_model_output_is_not_a_new_listing_version(self):
        task, brain = self.prepare()
        reviewer = uuid4()
        artifact = observe(self.dsn)["collections"][0]
        first = save_draft(self.dsn, task, expected_version=0,
            content_sha256=artifact["content_sha256"], request_key=uuid4(),
            reviewer_id=reviewer, edit=parse_edit(EDIT), confirmed=True)
        self.assertEqual(first["version"], 1)
        self.assertTrue(arm(self.dsn, task, reviewer, seconds=3600, confirmed=True))
        work = request_edit(self.dsn, task)
        self.assertEqual(work.status, "accept")
        # Repeat the current copy, varying whitespace only.
        brain.generate.return_value = EDIT.replace("Small wins. Big ambition.",
                                                  "Small wins.  Big ambition.")
        self.assertEqual(inference_tick(self.dsn, brain), "completed")
        self.assertEqual(apply_edit(self.dsn, work.task_id)["status"], "no_change")
        self.assertEqual(apply_edit(self.dsn, work.task_id)["status"], "no_change")
        with psycopg.connect(self.dsn) as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM sticker_listing_version").fetchone()[0], 1)
            self.assertEqual(conn.execute("SELECT count(*) FROM shop_edit_applied").fetchone()[0], 0)

    def test_revoked_work_cannot_be_rearmed(self):
        task, reviewer, work = self.generate()
        self.assertTrue(revoke(self.dsn, task, confirmed=True))
        self.assertEqual(apply_edit(self.dsn, work)["status"], "permit_required")
        self.assertTrue(arm(self.dsn, task, reviewer, seconds=3600, confirmed=True))
        self.assertEqual(apply_edit(self.dsn, work)["status"], "permit_required")
        with psycopg.connect(self.dsn) as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM sticker_listing_version").fetchone()[0],0)
