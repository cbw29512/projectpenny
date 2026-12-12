"""Episode direction and timing use actual verified cues."""
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
from scripts.episode_direction import project,direction
from scripts.animated_story_contract import story

ROOT=Path(__file__).resolve().parents[1]/"examples/faceless"

class EpisodeDirectionTests(TestCase):
    def test_complete_truth_day_direction(self):
        rows=direction(story(ROOT/"truth_day.json"),ROOT/"truth_day_episode_direction.json")
        self.assertEqual(len(rows),29)
        self.assertEqual(rows[-1]["scene"],30)

    def test_split_uses_actual_cue_boundary(self):
        old={"episode":"test","style":"comic","character":{"id":"maya"},
             "anchor_shot":"01-anchor","shots":[{"id":"01-anchor","scene":1}]}
        spec={"wide":"street","detail":"phone","maya":False}
        with patch("scripts.episode_direction.checked_bytes",return_value=b"fixture"), \
             patch("scripts.episode_direction.validate",return_value=[
                 (0,1000,"First"),(1100,2000,"Second"),(2400,3000,"Third")]):
            result=project(old,2,spec,"timed","First Second Third",3200)
        self.assertEqual([s["beat"] for s in result["shots"][1:]],["First","Second Third"])
