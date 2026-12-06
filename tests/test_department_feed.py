import json
from pathlib import Path
import tempfile
import unittest

from penny.runtime.department_feed import read_department, validate
from scripts.department_kiosk_patch import patch
from scripts.research_dashboard_run import collect_report, MODEL, PROFILE

class DepartmentFeedTests(unittest.TestCase):
    def setUp(self):
        self.row = dict(schema="penny-research-status/v1",run_id="run-1",state="running",
                        sampled_at=100,started_at=90,assignment="R001",model=MODEL,
                        phase="Running",tool_calls=None,sources=None,proposals=None)

    def test_missing_private_and_malformed(self):
        with tempfile.TemporaryDirectory() as root:
            root=Path(root)
            file=root/"research.json"
            self.assertIsNone(read_department("research",root))
            file.write_text(json.dumps(self.row))
            file.chmod(0o600)
            self.assertEqual(read_department("research",root),self.row)
            file.chmod(0o644)
            self.assertIsNone(read_department("research",root))
            file.chmod(0o600)
            file.write_text('{"schema":1,"schema":2}')
            self.assertIsNone(read_department("research",root))

    def test_unverified_proposals_only(self):
        p=dict(id="p1",title="Lead",summary="Unverified",source_count=None,status="approved")
        with self.assertRaises(ValueError):
            validate("research",{**self.row,"proposals":[p]})
        with self.assertRaises(ValueError):
            validate("research",{**self.row,"secret":"not for display"})

    def test_symlink_refused(self):
        with tempfile.TemporaryDirectory() as root:
            root=Path(root)
            real=root/"real.json"
            real.write_text(json.dumps(self.row))
            real.chmod(0o600)
            (root/"research.json").symlink_to(real)
            self.assertIsNone(read_department("research",root))

    def test_route_patch_and_reject_repeat(self):
        src = """from .kiosk_hermes import hermes_snapshot
import json
ROOT=None
assets={
    "/command-center-monitor.mjs": ROOT / "kiosk/command-center-monitor.mjs",
}
def get(self):
    if self.path == "/api/brains":
        body = json.dumps(self.server.brain_health.snapshot()).encode("utf-8")
    else:
        body = json.dumps(hermes_snapshot()).encode("utf-8")
    return body
"""
        result=patch(src)
        self.assertIn('"/research-view.mjs"',result)
        self.assertIn('with_department(hermes_snapshot(), "owner_escalations")',result)
        with self.assertRaises(ValueError):
            patch(result)

    def test_session_not_self_approved(self):
        session="local-"+"a"*64
        final=json.dumps({"status":"SUBMITTED_FOR_REVIEW","report":"Unverified report",
                          "proposals":[{"title":"Lead","summary":"Example"}]})
        row=dict(id=session,profile_name=PROFILE,model=MODEL,system_prompt_hash="digest",
                 tool_call_count=1,messages=[dict(session_id=session,role="user",content="R001"),
                                            dict(session_id=session,role="assistant",content=final)])
        raw=json.dumps(row).encode()
        outcome,calls,proposals=collect_report(raw,session,"R001","run")
        self.assertEqual((outcome,calls),("submitted",1))
        self.assertEqual(proposals[0]["status"],"unreviewed")
        self.assertIsNone(proposals[0]["source_count"])
        row["tool_call_count"]=0
        with self.assertRaises(ValueError):
            collect_report(json.dumps(row).encode(),session,"R001","run")

if __name__=="__main__":
    unittest.main()
