"""No ranked business can bypass existing active work or approvals."""
import unittest
from unittest.mock import patch,MagicMock
from uuid import uuid4
from penny.business.next_trial import next_trial_options


class NextTrialTests(unittest.TestCase):
    def setup_lock(self,lock,rows,pending=None,paused=False):
        conn=MagicMock()
        conn.execute.side_effect=[MagicMock(fetchone=lambda:pending),
                                  MagicMock(fetchall=lambda:rows)]
        lock.return_value.__enter__.return_value=(conn,{"paused":paused},100)
        return conn

    @patch("penny.business.next_trial.locked")
    def test_existing_work_precedes_scores(self,lock):
        q=uuid4()
        conn=self.setup_lock(lock,[],{"id":q,"action":"started"})
        result=next_trial_options("unused")
        self.assertEqual(result["opportunity_id"],str(q))
        self.assertEqual(result["options"],[])
        self.assertEqual(conn.execute.call_count,1)
        self.assertFalse(result["execution_authorized"])

    @patch("penny.business.next_trial.locked")
    def test_ranked_advice_retains_exploration(self,lock):
        self.setup_lock(lock,[dict(root_id=uuid4(),title="Stickers",
                                   score=2,missed=1,trials=3)])
        result=next_trial_options("unused")
        self.assertEqual(result["options"][0]["next_step"],"review_repeatability")
        self.assertTrue(result["exploration_available"])
        self.assertFalse(result["execution_authorized"])

    @patch("penny.business.next_trial.locked")
    def test_paused_and_empty(self,lock):
        self.setup_lock(lock,[],paused=True)
        self.assertEqual(next_trial_options("unused")["next_step"],"paused")
        self.setup_lock(lock,[])
        self.assertEqual(next_trial_options("unused")["next_step"],"discover")
