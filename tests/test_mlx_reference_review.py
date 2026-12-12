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


    def test_explicit_second_repair_preserves_prior_candidate(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from scripts.mlx_repair_lineage import repair_source
        row={"shot":"02-phone","action":"refine_character","next_attempt":1}
        batch={"shots":[row],"model":"penny:latest","model_digest":"a"*64,
               "anchor_sha256":"b"*64}
        result={"shot":"02-phone","action":"refine_character","attempt":1,
                "next_attempt":2,"rejected_sha256":"c"*64,"correction":"Remove digits"}
        review={"reviewer":"penny:latest","model_digest":"a"*64,
                "resident_context":131072,"review_authenticated":False,
                "publication_authorized":False}
        def read(path):
            return {"review.json":review,"brief.json":{"fixture":1},
                    "decision.json":result}.get(path.name,{})
        with TemporaryDirectory() as temp:
            root=Path(temp)
            art=root/"art"
            qc=root/"qc"
            art.mkdir()
            qc.mkdir()
            self.assertEqual(repair_source(None,root,batch,"02-phone"),(row,root))
            with self.assertRaises(ValueError):
                repair_source(None,root,batch,"02-phone",prior_artwork=art)
            with patch("scripts.mlx_repair_lineage.read_json",side_effect=read), \
                 patch("scripts.mlx_repair_lineage.bind_trial",return_value=("02-phone","c"*64)), \
                 patch("scripts.mlx_repair_lineage.reviewer",return_value={"fixture":1}), \
                 patch("scripts.mlx_repair_lineage.decide",return_value=result), \
                 patch("scripts.mlx_repair_lineage.selected",return_value=b"fixture") as selected:
                self.assertEqual(repair_source(None,root,batch,"02-phone",
                    prior_artwork=art,prior_review=qc),(result,art.resolve()))
                selected.assert_called_once_with(None,art.resolve(),"02-phone","c"*64)
                review["model_digest"]="wrong"
                with self.assertRaises(ValueError):
                    repair_source(None,root,batch,"02-phone",prior_artwork=art,prior_review=qc)

    def test_second_prompt_does_not_reintroduce_original_composition(self):
        from scripts.trial_mlx_reference_edit import build_prompt
        prompt=build_prompt({}, {}, {"next_attempt":2,"correction":"Remove digits"})
        self.assertIn("Remove digits",prompt)
        self.assertIn("Preserve the rest",prompt)
