"""Anchor must pass before it is used as a cross-shot reference."""
import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
from scripts.inspect_opening_artwork import run

class OpeningReviewTests(TestCase):
    def test_anchor_hold_blocks_comparisons(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan=Path(tmp)/"plan.json"
            plan.write_text("{}")
            out=Path(tmp)/"review"
            data={"anchor_shot":"anchor","shots":[{"id":"anchor","scene":1},
                                                {"id":"next","scene":1}]}
            calls=[]
            def inspect(p,shot,a,o,anchor,digest,root,**kw):
                calls.append((shot,anchor))
                root.mkdir()
                (root/"review.json").write_text("{}")
                return {"action":"hold"}
            with patch("scripts.inspect_opening_artwork.load_plan",return_value=data):
                result=run(plan,tmp,"penny:latest","a"*64,out,inspector=inspect,
                           preflight=lambda *a,**kw:None)
            self.assertEqual(calls,[("anchor",None)])
            self.assertEqual(result["unreviewed"],["next"])
            self.assertFalse(result["complete"])
            self.assertFalse(result["native_accepted"])

    def test_explicit_resident_context_propagates_to_inspector(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan=Path(tmp)/"plan.json"
            plan.write_text("{}")
            data={"anchor_shot":"anchor","shots":[{"id":"anchor","scene":1}]}
            seen=[]
            def preflight(digest,**kw):
                seen.append(kw)
            def inspect(p,shot,a,o,anchor,digest,root,**kw):
                seen.append(kw)
                root.mkdir()
                (root/"review.json").write_text("{}")
                return {"action":"hold"}
            with patch("scripts.inspect_opening_artwork.load_plan",return_value=data):
                result=run(plan,tmp,"penny:latest","a"*64,Path(tmp)/"review",
                           inspector=inspect,preflight=preflight,resident_context=131072)
            self.assertEqual([kw["resident_context"] for kw in seen],[131072,131072])
            self.assertFalse(result["native_accepted"])
