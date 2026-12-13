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


    def test_actual_continuation_plan_loads_in_existing_renderer(self):
        import json
        from tempfile import TemporaryDirectory
        from scripts.cinematic_shot_graph import load_plan,workflow
        old=load_plan(ROOT/"truth_day_opening_shots.json")
        data=story(ROOT/"truth_day.json")
        spec=direction(data,ROOT/"truth_day_episode_direction.json")[0]
        text=spec["narration"]
        # Synthetic cue timing only: preserve the entire actual scene script.
        words=text.split()
        midpoint=len(words)//2
        with patch("scripts.episode_direction.checked_bytes",return_value=b"fixture"), \
             patch("scripts.episode_direction.validate",return_value=[
                 (0,9000," ".join(words[:midpoint])),
                 (10000,19000," ".join(words[midpoint:]))]):
            projected=project(old,2,spec,"timed",text,20000)
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/"plan.json"
            path.write_text(json.dumps(projected))
            loaded=load_plan(path)
            self.assertEqual([s["id"] for s in loaded["shots"][1:]],
                             ["02-view-1","02-view-2"])
            graph=workflow(loaded,loaded["shots"][1],"sd_xl_base_1.0.safetensors",1,"test")
            self.assertIn(spec["wide"],graph["2"]["inputs"]["text"])
            self.assertNotIn(loaded["character"]["description"],graph["2"]["inputs"]["text"])


    def test_successor_direction_includes_first_scene_but_not_reference_shot(self):
        import json
        from tempfile import TemporaryDirectory
        from scripts.cinematic_shot_graph import load_plan
        old=load_plan(ROOT/"truth_day_opening_shots.json")
        data={"title":"A new episode","scenes":[{"narration":"First words. Second words."}]}
        spec={"scene":1,"narration":data["scenes"][0]["narration"],"maya":True,
              "wide":"Maya at a station","detail":"Maya holding a ticket"}
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/"direction.json"
            path.write_text(json.dumps({"schema":"penny.episode-direction/v2",
                                       "title":data["title"],"scenes":[spec]}))
            self.assertEqual(direction(data,path,successor=True),[spec])
            with self.assertRaises(ValueError):
                direction(data,path)
            with patch("scripts.episode_direction.checked_bytes",return_value=b"fixture"), \
                 patch("scripts.episode_direction.validate",return_value=[
                     (0,1000,"First words."),(1500,2500,"Second words.")]):
                result=project(old,1,spec,"timed",spec["narration"],3000,successor_title=data["title"])
            plan=Path(tmp)/"plan.json"
            plan.write_text(json.dumps(result))
            checked=load_plan(plan)
            self.assertEqual(checked["episode"],data["title"])
            self.assertEqual(checked["shots"][0]["scene"],51)
            self.assertEqual([s["id"] for s in checked["shots"] if s["scene"]==1],
                             ["01-view-1","01-view-2"])
