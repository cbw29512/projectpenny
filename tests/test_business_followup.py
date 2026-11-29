"""Follow-up admission remains bounded and explicitly authorized."""
import unittest
from unittest.mock import patch,MagicMock
from uuid import uuid4
from penny.business.followup import plan_followup,followup_brief


class FollowupTests(unittest.TestCase):
    def test_brief_distinguishes_wins_from_sales(self):
        brief=followup_brief(dict(title="Stickers",score=2,missed=1,trials=3))
        self.assertIn("not sales",brief)
        self.assertIn('"wins": 2',brief)
        self.assertIn("existing hardware",brief)

    def test_confirmation_required(self):
        self.assertEqual(plan_followup("unused",uuid4(),reviewer_id=uuid4()).status,"denied")

    @patch("penny.business.followup.rest_closed",return_value=False)
    @patch("penny.business.followup.locked")
    @patch("penny.business.followup._submit_draft_locked")
    def test_admission_preserves_review_gate(self,submit,lock,rest):
        conn=MagicMock()
        lock.return_value.__enter__.return_value=(conn,{"paused":False},100)
        results=[{"enabled":True,"uncertain":False},None,
                 dict(title="Stickers",score=2,missed=1,trials=3),None,{"pending":1}]
        conn.execute.side_effect=[MagicMock(fetchone=lambda value=v:value) for v in results]
        self.assertEqual(plan_followup("unused",uuid4(),reviewer_id=uuid4(),confirmed=True).status,
                         "candidate_review_required")
        submit.assert_not_called()
