"""Shop monitoring is bounded, private and never invents business activity."""
import time
import unittest
from uuid import uuid4
from unittest.mock import Mock, patch

from database_fixture import DSN, DatabaseFixture
import test_sticker_workshop as fixture
from penny.business.shop_observation import observe
from penny.business.sticker_workshop import render_private
from penny.business.preview import approve, withdraw
from penny.scheduler.worker import run_once, WorkerResult


class ObservationPolicyTests(unittest.TestCase):
    def test_invalid_limit_never_connects(self):
        with patch("penny.business.shop_observation.locked") as lock:
            for limit in (True, 0, 21, "20"):
                with self.assertRaises(ValueError):
                    observe("unused", limit=limit)
            lock.assert_not_called()

    def test_denied_policy_never_connects(self):
        with patch("penny.business.shop_observation.locked") as lock, \
             patch("penny.business.shop_observation.authorize", return_value=Mock(allowed=False)):
            self.assertIsNone(observe("unused"))
            lock.assert_not_called()


@unittest.skipUnless(DSN, "disposable PostgreSQL not configured")
class ShopObservationTests(DatabaseFixture):
    start = fixture.StickerWorkshopTests.start

    def test_private_collection_and_live_preview(self):
        task = self.start()
        brain = Mock()
        brain.generate.return_value = fixture.RAW
        self.assertEqual(run_once(self.store, brain), WorkerResult.COMPLETED)
        state = observe(self.dsn)
        self.assertEqual(state["collections"][0]["artifact_status"], "not_staged")
        artifact = render_private(self.dsn, task, confirmed=True)
        reviewer = uuid4()
        preview = approve(self.dsn, task, source_ref="shop-preview",
            artifact_sha256=artifact["content_sha256"], title="Sticker beta",
            preview_text="Private approved excerpt", reviewer_id=reviewer,
            evidence_ref="private:review", evidence=b"synthetic",
            expires_at=int(time.time())+300, confirmed=True).entry_id
        state = observe(self.dsn)
        item = state["collections"][0]
        self.assertEqual(item["task_id"], str(task))
        self.assertEqual(item["quality_status"], "unreviewed")
        self.assertEqual(item["feedback"]["status"], "insufficient_sample")
        self.assertEqual(item["feedback"]["preview_id"], str(preview))
        self.assertNotIn("eligible_count", item["feedback"])
        self.assertEqual(item["sales"], {"status": "unavailable"})
        self.assertEqual(state["orders"], {"status": "unavailable"})
        self.assertNotIn("<svg", str(state))
        self.assertNotIn("Private approved excerpt", str(state))
        self.assertFalse(state["live_checkout_authorized"])
        self.assertTrue(withdraw(self.dsn, preview, reviewer_id=reviewer,
            evidence_ref="private:withdraw", evidence=b"synthetic", confirmed=True))
        self.assertEqual(observe(self.dsn)["collections"][0]["feedback"],
                         {"status": "unavailable"})
