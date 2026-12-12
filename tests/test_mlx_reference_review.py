"""A successful render is not visual approval; verify immutable repair scope."""
from unittest import TestCase
from scripts.mlx_reference_models import MODELS
from scripts.review_mlx_reference_edit import bind_trial


class MLXReviewHandoffTests(TestCase):
    def test_repair_binding_and_tamper_rejection(self):
        name,rev=MODELS["q6"]
        row={"shot":"02-phone","action":"refine_character","rejected_sha256":"b"*64,
             "direction_sha256":"c"*64,"next_attempt":1,"review_sha256":"d"*64}
        batch={"shots":[row],"plan_sha256":"a"*64,"anchor_sha256":"e"*64}
        trial={"schema":"penny.mlx-reference-trial/v1","precision":"q6",
               "model":name,"revision":rev,"decision":row,"anchor_sha256":"e"*64,
               "native_accepted":False,"publication_authorized":False}
        report={"schema":"penny.opening-artwork/v1","checkpoint":name+"@"+rev,
                "plan_sha256":"a"*64,"anchor_sha256":"e"*64,"composition_sha256":"b"*64,
                "direction_sha256":"c"*64,"repair_attempt":1,"repair_review_sha256":"d"*64,
                "creative_approved":False,"native_accepted":False,
                "publication_authorized":False,"requires_new_visual_review":True,
                "candidates":[{"shot":"02-phone","sha256":"f"*64}]}
        self.assertEqual(bind_trial(batch,report,trial),("02-phone","f"*64))
        for key,value in (("repair_attempt",2),("anchor_sha256","0"*64),
                          ("native_accepted",True),("repair_review_sha256","0"*64)):
            with self.assertRaises(ValueError):
                bind_trial(batch,{**report,key:value},trial)
        with self.assertRaises(ValueError):
            bind_trial(batch,report,{**trial,"precision":"q8"})
