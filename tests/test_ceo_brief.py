"""Private CEO reporting: evidence only, no task admission or authority changes."""
import unittest
from unittest.mock import Mock, patch
from uuid import uuid4

import psycopg
from database_fixture import DSN, DatabaseFixture
from penny.business.ceo_brief import executive_brief, priority
from penny.business.sticker_workshop import render_private
from penny.scheduler.worker import run_once, WorkerResult
from penny.auth.session import issue_session
from penny.community.intake import submit_suggestion
import test_sticker_workshop as fixture


class AgendaTests(unittest.TestCase):
    def test_priority_respects_operational_gates(self):
        scheduler = dict(paused=False, rest=False, inference="ready", queued=0, running=0)
        community = dict(pending=1)
        shop = dict(unreviewed_quality=1, without_listing=1)
        for change, expected in [
            ({"paused": True}, "paused"),
            ({"inference": "blocked"}, "verify_inference"),
            ({"rest": True}, "respect_rest"),
            ({"queued": 1}, "finish_existing_work"),
            ({"running": 1}, "finish_existing_work"),
            ({}, "review_product_quality"),
        ]:
            self.assertEqual(priority(scheduler | change, community, shop), expected)
        shop["unreviewed_quality"] = 0
        self.assertEqual(priority(scheduler, community, shop), "evaluate_community_ideas")
        community["pending"] = 0
        self.assertEqual(priority(scheduler, community, shop), "prepare_private_listing")
        shop["without_listing"] = 0
        self.assertEqual(priority(scheduler, community, shop), "review_business_opportunities")

    def test_denied_never_connects(self):
        with patch("penny.business.ceo_brief.locked") as lock, patch(
                "penny.business.ceo_brief.authorize", return_value=Mock(allowed=False)):
            self.assertIsNone(executive_brief("unused"))
            lock.assert_not_called()


@unittest.skipUnless(DSN, "disposable PostgreSQL not configured")
class ExecutiveBriefTests(DatabaseFixture):
    start = fixture.StickerWorkshopTests.start

    def test_real_state_without_private_text_or_invented_money(self):
        task = self.start()
        brain = Mock()
        brain.generate.return_value = fixture.RAW
        self.assertEqual(run_once(self.store, brain), WorkerResult.COMPLETED)
        self.assertIsNotNone(render_private(self.dsn, task, confirmed=True))
        member = uuid4()
        token = issue_session(self.dsn, member).token
        text = "A private visitor idea"
        self.assertEqual(submit_suggestion(self.dsn, token, key="one", body=text).status,
                         "accepted")
        with psycopg.connect(self.dsn) as conn:
            conn.execute("UPDATE inference_runtime SET enabled=true")
            conn.execute("UPDATE scheduler_control SET rest_enabled=false")
        report = executive_brief(self.dsn)
        self.assertEqual(report["schema"], "penny-ceo-brief-v1")
        self.assertEqual(report["scheduler"]["internal_outcomes_24h"]["succeeded"], 1)
        self.assertEqual(report["community"]["pending"], 1)
        self.assertEqual(report["business"]["started"], 1)
        self.assertEqual(report["shop"]["private_prototypes"], 1)
        self.assertEqual(report["shop"]["unreviewed_quality"], 1)
        self.assertEqual(report["finance"]["status"], "unavailable")
        self.assertIsNone(report["finance"]["recorded"])
        self.assertEqual(report["agenda"], "review_product_quality")
        self.assertFalse(report["execution_authorized"])
        self.assertNotIn(text, str(report))
        self.assertNotIn(str(member), str(report))
        self.assertNotIn(str(task), str(report))
        self.assertNotIn("<svg", str(report))
        with psycopg.connect(self.dsn) as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM work_task").fetchone()[0], 1)
            conn.execute("UPDATE scheduler_control SET paused=true")
        self.assertEqual(executive_brief(self.dsn)["agenda"], "paused")
