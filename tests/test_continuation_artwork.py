"""Preserve original review contracts and refuse unverified continuation references."""
from unittest import TestCase
from unittest.mock import patch
from scripts.continuation_artwork_contract import anchor_source
from scripts.trial_mlx_reference_edit import build_prompt

class ContinuationTests(TestCase):
    def test_missing_retained_anchor_refused(self):
        with patch("scripts.continuation_artwork_contract.compile_repairs",return_value={
            "shots":[{"shot":"a","action":"hold"}],"model":"penny:latest"}), \
             patch("scripts.continuation_artwork_contract.load_plan",return_value={"anchor_shot":"a"}), \
             patch("scripts.continuation_artwork_contract.selected") as read:
            with self.assertRaises(ValueError):
                anchor_source("p","o","r")
            read.assert_not_called()

    def test_nonopening_prompt_uses_new_environment(self):
        plan={"schema":"penny.video-shot-plan/v2","character":{"description":"identity"},
              "continuity":"office","style":"comic"}
        text=build_prompt(plan,{"prompt":"desk"},{"next_attempt":1,"correction":"phone"})
        self.assertIn("new scene location",text)
        self.assertNotIn("bedroom continuity",text)
