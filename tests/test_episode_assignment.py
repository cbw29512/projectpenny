"""Assignment data cannot select executable commands or replay foreign outputs."""
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from scripts.episode_assignment_inputs import EpisodeInputs,load
from scripts.episode_assignment_stages import stages
from scripts.run_episode_assignment import execute,snapshot,gate


class AssignmentTests(TestCase):
    def test_plan_no_execution(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            work=root/"work"
            work.mkdir()
            job=EpisodeInputs("t_12345678",work,work/"storyboard.json",work/"direction.json",
                               {"story_sha256":"a"*64}, {})
            with patch("scripts.run_episode_assignment.load",return_value=job), \
                 patch("scripts.run_episode_assignment.stages",return_value=[("narration",None,None,None)]), \
                 patch("scripts.run_episode_assignment.subprocess.run") as child:
                output=root/"output"
                output.mkdir()
                result=execute(job.task_id,work,"profile","digest",output)
                self.assertEqual(result["state"],"planned")
                self.assertFalse((output/job.task_id).exists())
                child.assert_not_called()

    def test_snapshot_is_immutable_across_revisions(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            a,b=root/"storyboard.json",root/"direction.json"
            a.write_bytes(b"story")
            b.write_bytes(b"direction")
            identity={"story_sha256":sha256(b"story").hexdigest(),
                      "direction_sha256":sha256(b"direction").hexdigest()}
            job=EpisodeInputs("t_12345678",root,a,b,identity,{})
            snapshot(job,root)
            snapshot(job,root)
            changed=EpisodeInputs(job.task_id,root,a,b,{**identity,"story_sha256":"0"*64},{})
            with self.assertRaises(ValueError):
                snapshot(changed,root)

    def test_stage_commands_fixed_and_successor_first_scene(self):
        p={k:"/approved/"+k for k in ("voice_python","voice_model","reference","transcript",
            "mpt_python","mpt","whisper","mlx_python","mlx_model","opening","originals",
            "reviews","model_digest","checkpoint")}
        job=EpisodeInputs("t_12345678",Path("/work"),Path("/work/storyboard.json"),
                           Path("/work/direction.json"),{},p)
        plan=stages(job,Path("/private/task"))
        self.assertEqual([s[0] for s in plan],["narration","captions","scenes","assembly","review"])
        self.assertIn("--successor",plan[2][3])
        self.assertNotIn("/bin/sh",sum(([str(x) for x in s[3]] for s in plan),[]))

    def test_stage_gate_does_not_infer_authority_or_ignore_holds(self):
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/"report.json"
            row={"complete":True,"held":[{"scene":2}],"native_accepted":False,
                 "publication_authorized":False,"story_sha256":"a"}
            path.write_text(json.dumps(row))
            self.assertEqual(gate(path,"complete",{"story_sha256":"a"}),"held")
            path.write_text(json.dumps({**row,"native_accepted":True}))
            with self.assertRaises(ValueError):
                gate(path,"complete",{"story_sha256":"a"})

    def test_profile_cannot_come_from_producer_workspace(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            path=root/"profile.json"
            path.write_text("{}")
            with self.assertRaises(ValueError):
                load("t_12345678",root,path,sha256(path.read_bytes()).hexdigest())
