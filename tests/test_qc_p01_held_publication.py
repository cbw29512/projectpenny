"""Verify the held publication sequence without real services or native DB writes."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from install_p01_policy_held import held_publication


class HeldPublicationTests(unittest.TestCase):
    def setUp(self):
        self.events=[]
        self.running={42}

    def record(self,name):
        self.events.append(name)

    def service(self,action):
        self.record(action)
        self.running={43} if action=="start" else set()

    def wait(self,running):
        self.record("running" if running else "stopped")
        if bool(self.running)!=running:
            raise RuntimeError("Unexpected fixture service state")

    def run_publication(self,*,publish=None,plan=None):
        return held_publication(plan=plan or (lambda:self.record("plan")),
            publish=publish or (lambda:self.record("publish")),
            check=lambda:self.record("check"),pids=lambda:self.running,
            service=self.service,wait=self.wait)

    def test_success_orders_native_maintenance(self):
        self.run_publication()
        self.assertEqual(self.events,["plan","check","stop","stopped","check",
                                      "publish","check","start","running"])
        self.assertEqual(self.running,{43})

    def test_invalid_plan_does_not_stop_gateway(self):
        def fail():
            raise ValueError("Invalid fixture")
        with self.assertRaises(ValueError):
            self.run_publication(plan=fail)
        self.assertEqual(self.events,[])
        self.assertEqual(self.running,{42})

    def test_uncertain_publication_never_starts_gateway(self):
        def fail():
            self.record("publish")
            raise RuntimeError("Uncertain write")
        with self.assertRaises(RuntimeError):
            self.run_publication(publish=fail)
        self.assertNotIn("start",self.events)
        self.assertFalse(self.running)

    def test_unexpected_gateway_reappearance_refused(self):
        def publish():
            self.running={99}
        with self.assertRaisesRegex(ValueError,"restarted"):
            self.run_publication(publish=publish)
        self.assertNotIn("start",self.events)


if __name__=="__main__":
    unittest.main()
