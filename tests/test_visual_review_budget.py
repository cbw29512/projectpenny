"""Fast QC must retain strict evidence and never resubmit uncertain transport."""
from unittest import TestCase
from scripts.visual_review_budget import review_with_budget
from scripts.local_visual_observer import parse_observation, CRITERIA
import json

MODEL="penny:latest"
PAYLOAD={"model":MODEL,"options":{"num_ctx":131072,"num_predict":4096},
         "messages":[{"role":"system","content":"Inspect."},{"role":"user","images":["fixture"]}],
         "keep_alive":-1}


def reply(state="pass",reason="stop"):
    return {"model":MODEL,"done":True,"done_reason":reason,"eval_count":211,
            "message":{"role":"assistant","content":json.dumps({
                "criteria":{k:{"status":state,"observation":"fixture"} for k in CRITERIA},
                "correction":"Fix defect" if state=="fail" else ""})}}


class VisualBudgetTests(TestCase):
    def execute(self, responses, fast=True):
        sent,records,verified=[],[],[]
        def request(body,timeout):
            sent.append((body,timeout))
            value=responses.pop(0)
            if isinstance(value,Exception):
                raise value
            return value
        outcome=review_with_budget(PAYLOAD,request,
            lambda r:parse_observation(r,model=MODEL),lambda:verified.append(True),
            records.append,fast=fast)
        return outcome,sent,records,verified

    def test_complete_routine_fail_needs_no_more_reasoning(self):
        result,sent,records,verified=self.execute([reply("fail")])
        self.assertEqual(set(result["criteria"]),set(CRITERIA))
        body,timeout=sent[0]
        self.assertEqual((body["think"],body["options"]["num_predict"],timeout),(False,1024,90))
        self.assertEqual(body["options"]["num_ctx"],131072)
        self.assertEqual(body["keep_alive"],-1)
        self.assertEqual(body["messages"][1],PAYLOAD["messages"][1])
        self.assertEqual(records[0]["eval_count"],211)
        self.assertEqual(len(verified),1)

    def test_finished_incomplete_or_uncertain_escalates_once(self):
        for first in (reply(reason="length"),reply("blocked")):
            result,sent,records,verified=self.execute([first,reply("fail")])
            self.assertEqual(len(sent),2)
            self.assertEqual((sent[1][0]["think"],sent[1][0]["options"]["num_predict"],sent[1][1]),(True,4096,300))
            self.assertEqual(records[1]["status"],"observed")
            self.assertEqual(len(verified),2)

    def test_transport_timeout_never_retries(self):
        sent,records=[],[]
        def request(body,timeout):
            sent.append(body)
            raise TimeoutError("fixture")
        with self.assertRaises(TimeoutError):
            review_with_budget(PAYLOAD,request,lambda r:None,lambda:None,records.append,fast=True)
        self.assertEqual(len(sent),1)
        self.assertEqual(records[0]["status"],"transport_failed")
        self.assertIsNone(records[0]["eval_count"])

    def test_baseline_remains_default(self):
        _,sent,_,_=self.execute([reply()],fast=False)
        self.assertNotIn("think",sent[0][0])
        self.assertEqual(sent[0][1],300)
