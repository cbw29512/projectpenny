"""Private sticker listing versions cannot overwrite history or publish."""
import unittest
from uuid import uuid4
from unittest.mock import Mock, patch

from database_fixture import DSN, DatabaseFixture
import test_sticker_workshop as fixture
from penny.business.sticker_workshop import render_private
from penny.business.sticker_listing import ListingEdit, save_draft
from penny.business.shop_observation import observe
from penny.scheduler.worker import run_once, WorkerResult
import psycopg


class ListingValidationTests(unittest.TestCase):
    def test_bounds(self):
        self.assertTrue(ListingEdit("Title", "Description", True, 0).valid())
        for edit in (ListingEdit("", "Description", True, 0),
                     ListingEdit("Title", "x"*1001, True, 0),
                     ListingEdit("Title", "Description", 1, 0),
                     ListingEdit("Title", "Description", True, False),
                     ListingEdit("Title", "Description", True, 1000)):
            self.assertFalse(edit.valid())

    def test_confirmation_required(self):
        with patch("penny.business.sticker_listing.locked") as lock:
            result = save_draft("unused", uuid4(), expected_version=0,
                content_sha256="a"*64, request_key=uuid4(), reviewer_id=uuid4(),
                edit=ListingEdit("Title", "Description", False, 1))
            self.assertEqual(result["status"], "denied")
            lock.assert_not_called()


@unittest.skipUnless(DSN, "disposable PostgreSQL not configured")
class ListingDraftTests(DatabaseFixture):
    start = fixture.StickerWorkshopTests.start

    def test_versions_replay_and_conflict(self):
        task = self.start()
        brain = Mock()
        brain.generate.return_value = fixture.RAW
        self.assertEqual(run_once(self.store, brain), WorkerResult.COMPLETED)
        artifact = render_private(self.dsn, task, confirmed=True)
        args = dict(expected_version=0, content_sha256=artifact["content_sha256"],
                    request_key=uuid4(), reviewer_id=uuid4(), confirmed=True,
                    edit=ListingEdit("First pack", "Original designs", False, 10))
        first = save_draft(self.dsn, task, **args)
        self.assertEqual(first["version"], 1)
        self.assertFalse(first["commercial_release_authorized"])
        self.assertFalse(first["public_release_authorized"])
        self.assertTrue(save_draft(self.dsn, task, **args)["replayed"])
        new = args | {"request_key": uuid4(),
                      "edit": ListingEdit("First pack", "Updated copy", True, 1)}
        self.assertEqual(save_draft(self.dsn, task, **new)["status"], "version_conflict")
        self.assertEqual(save_draft(self.dsn, task, **(new | {"expected_version": 1,
                         "content_sha256": "0"*64}))["status"], "source_unavailable")
        self.assertEqual(save_draft(self.dsn, task, **(new | {"expected_version": 1}))["version"], 2)
        self.assertTrue(save_draft(self.dsn, task, **args)["replayed"])
        draft = observe(self.dsn)["collections"][0]["listing_draft"]
        self.assertEqual(draft, {"version": 2, "title": "First pack",
                                 "description": "Updated copy", "featured": True,
                                 "display_order": 1})
        with psycopg.connect(self.dsn) as conn:
            self.assertEqual(conn.execute("""SELECT version,featured
                FROM sticker_listing_version ORDER BY version""").fetchall(),
                [(1, False), (2, True)])
            self.assertEqual(conn.execute("SELECT count(*) FROM vault_entry").fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT count(*) FROM business_product").fetchone()[0], 0)
