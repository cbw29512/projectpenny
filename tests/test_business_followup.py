"""Follow-up admission remains bounded and explicitly authorized."""
import unittest
from unittest.mock import patch,MagicMock
from uuid import uuid4
from penny.business.followup import plan_followup,followup_brief,followup_prompt,trial_history_locked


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

    def test_bounded_context_contains_actual_trials_not_claims(self):
        import json
        from penny.business.draft_admission import PROMPT
        row=dict(title="Stickers",score=1,missed=1,trials=3)
        history=[dict(metric="qualified_interest",target=10,outcome="measured",observed=2,at=10),
                 dict(metric="qualified_interest",target=5,outcome="stopped",observed=None,at=9)]
        prompt=followup_prompt(row,history)
        text=json.loads(prompt[len(PROMPT):])
        self.assertIn('"observed":2',text)
        self.assertIn('"observed":null',text)
        self.assertIn("not failed sales",text)
        self.assertIn("changed hypothesis or new evidence",text)
        self.assertLessEqual(len(prompt),2000)

    def test_history_only_reads_bounded_terminal_records(self):
        conn=MagicMock()
        conn.execute.return_value.fetchall.return_value=[
            dict(metric="prototype_checks_passed",target=5,action="measured",measured_count=3,recorded_at=8)]
        root=uuid4()
        self.assertEqual(trial_history_locked(conn,root),[
            dict(metric="prototype_checks_passed",target=5,outcome="measured",observed=3,at=8)])
        query,params=conn.execute.call_args.args
        self.assertIn("LIMIT 3",query)
        self.assertIn("coalesce(l.root_id,b.id)",query)
        self.assertEqual(params,(root,))
