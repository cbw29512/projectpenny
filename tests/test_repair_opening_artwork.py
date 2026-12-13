"""Exercise original review-to-repair binding with actual contract decisions."""
import json
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from scripts.opening_repair_contract import compile_repairs
from scripts.visual_review_contract import CRITERIA,decide
from scripts.cinematic_shot_graph import load_plan
from scripts.repair_opening_artwork import idle

PLAN=Path(__file__).resolve().parents[1]/"examples/faceless/truth_day_opening_shots.json"


class OpeningRepairTests(TestCase):
    def test_complete_review_and_anchor_binding(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            art=root/"art"
            art.mkdir()
            plan=load_plan(PLAN)
            shots=[s["id"] for s in plan["shots"] if s["scene"]==1]
            ph=sha256(PLAN.read_bytes()).hexdigest()
            candidates=[{"shot":s,"sha256":sha256(s.encode()).hexdigest()} for s in shots]
            (art/"report.json").write_text(json.dumps({"candidates":candidates}))
            ah=sha256((art/"report.json").read_bytes()).hexdigest()
            reviews=[]
            model="penny:latest"
            def brief(p,s,a,o,anchor):
                return {"shot":s,"anchor":anchor}
            with patch("scripts.visual_review_contract.selected",return_value=b"fixture"), \
                 patch("scripts.opening_repair_contract.reviewer",side_effect=brief):
                for i,c in enumerate(candidates):
                    s=c["shot"]
                    folder=root/s
                    folder.mkdir()
                    (folder/"brief.json").write_text(json.dumps(brief(PLAN,s,art,art,
                        None if i==0 else candidates[0]["sha256"])))
                    r={"schema":"penny.visual-review/v1","shot":s,"attempt":0,
                        "plan_sha256":ph,"direction_sha256":plan["direction_sha256"],
                        "artwork_report_sha256":ah,"reviewer":model,"model_digest":"a"*64,
                        "review_authenticated":False,"candidates":[{"sha256":c["sha256"],
                        "criteria":{k:{"status":"fail" if i and k=="composition" else "pass",
                                       "observation":"fixture"} for k in CRITERIA},
                        "correction":"Correct framing" if i else ""}]}
                    path=folder/"review.json"
                    path.write_text(json.dumps(r))
                    decision=decide(PLAN,art,path)
                    (folder/"decision.json").write_text(json.dumps(decision))
                    reviews.append({"shot":s,"action":decision["action"],"decision":decision,
                                    "review_sha256":sha256(path.read_bytes()).hexdigest()})
                summary={"schema":"penny.private-opening-review/v1","plan_sha256":ph,
                    "complete":True,"unreviewed":[],"review_authenticated":False,
                    "native_accepted":False,"publication_authorized":False,"model":model,
                    "model_digest":"a"*64,"anchor_sha256":candidates[0]["sha256"],"reviewed":reviews}
                (root/"report.json").write_text(json.dumps(summary))
                result=compile_repairs(PLAN,art,root)
                self.assertEqual([r["action"] for r in result["shots"]],
                                 ["retain_candidate"]+["refine_character"]*4)
                self.assertFalse(result["native_accepted"])
                (root/shots[1]/"brief.json").write_text("{}")
                with self.assertRaises(ValueError):
                    compile_repairs(PLAN,art,root)

    def test_no_competing_inference_or_render(self):
        empty=lambda p:{"queue_running":[],"queue_pending":[]}
        idle(empty,lambda *a,**kw:{"models":[]})
        with self.assertRaises(ValueError):
            idle(empty,lambda *a,**kw:{"models":[{"name":"penny:latest"}]})
        with self.assertRaises(ValueError):
            idle(lambda p:{"queue_running":[1],"queue_pending":[]},
                 lambda *a,**kw:{"models":[]})
