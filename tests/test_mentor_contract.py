"""Offline Big Brother protocol, with exact evidence and no delegated authority."""
import copy
import unittest
from uuid import uuid4

from penny.business.mentor_contract import route, valid_assignment
from penny.business.mentor_proposal import rehearse


def lesson():
    return {"format":"penny-sticker-lesson-v1","parent_task_id":str(uuid4()),
        "experiment_id":str(uuid4()),"failed_task_id":str(uuid4()),
        "parent_sha256":"a"*64,"failed_result_sha256":"b"*64,
        "observed_failure_codes":["lines_must_be_array","phrase_length"],
        "proposed_strategy":"fixed_single_phrase_json_schema",
        "recovery":{"status":"not_requested","task_id":None,
                    "result_sha256":None,"artifact_sha256":None},
        "memory_approved":False,"commercial_release_authorized":False}


class MentorContractTests(unittest.TestCase):
    def test_deterministic_assignment_and_offline(self):
        source=lesson()
        self.assertEqual(route(source,available=False),
            {"status":"mentor_unavailable","assignment":None})
        result=route(source,available=True)
        self.assertEqual(result["status"],"mentor_proposed")
        self.assertTrue(valid_assignment(result["assignment"]))
        self.assertEqual(result,route(copy.deepcopy(source),available=True))
        other=copy.deepcopy(source)
        other["failed_result_sha256"]="c"*64
        self.assertNotEqual(result,route(other,available=True))
        result["assignment"]["observed_failure_codes"].append("invalid_json")
        self.assertEqual(source["observed_failure_codes"],
                         ["lines_must_be_array","phrase_length"])
        self.assertFalse(valid_assignment(result["assignment"]))

    def test_no_duplicate_local_recovery_or_forged_authority(self):
        source=lesson()
        for status in ("queued","running","validation_passed","private_artwork_staged"):
            sample=copy.deepcopy(source)
            sample["recovery"]["status"]=status
            self.assertEqual(route(sample,available=True)["status"],"local_recovery_exists")
        for key,value in (("memory_approved",True),("commercial_release_authorized",True),
                          ("observed_failure_codes",["arbitrary instructions"]),
                          ("observed_failure_codes",["quality_or_originality"]),
                          ("observed_failure_codes",["phrase_length","phrase_length"]),
                          ("failed_result_sha256","bad"),("failed_task_id",None),
                          ("raw_result","private generated text")):
            sample=copy.deepcopy(source)
            sample[key]=value
            self.assertEqual(route(sample,available=True)["status"],"invalid_evidence")

    def test_quarantine_is_not_approval(self):
        proposal=route(lesson(),available=True)
        reply={"assignment_id":proposal["assignment"]["assignment_id"],
               "procedure":"Use a fixed schema for six single phrase stickers.",
               "test_proposal":"Compare held out schema compliance before and after."}
        result=rehearse(proposal,reply)
        self.assertEqual(result["status"],"quarantined_advice")
        self.assertFalse(result["memory_approved"])
        self.assertFalse(result["commercial_release_authorized"])
        self.assertIsNone(rehearse(proposal,reply|{"memory_approved":True}))
        self.assertIsNone(rehearse(proposal,reply|{"assignment_id":"c"*64}))
        self.assertIsNone(rehearse(proposal,reply|{"procedure":"x"*1001}))
        self.assertIsNone(rehearse(proposal,reply|{"test_proposal":"a\nb"}))
        self.assertIsNone(rehearse(route(lesson(),available=False),reply))
