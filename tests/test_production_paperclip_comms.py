import unittest
from penny.runtime.paperclip_comms import evaluate


class CommsQualificationTests(unittest.TestCase):
    def setUp(self):
        self.agent = {"adapterType": "hermes_local", "adapterConfig": {
            "model": "penny:latest", "provider": "custom", "quiet": True},
            "runtimeConfig": {"heartbeat": {"enabled": False,
                "wakeOnDemand": True, "maxConcurrentRuns": 1}}}
        self.run = {"status": "succeeded", "exitCode": 0,
                    "resultJson": {"result": "PENNY-COMMS-PASS"}}

    def gates(self, approved="digest", actual="digest"):
        return evaluate(self.agent, self.run, "PENNY-COMMS-PASS", approved, actual)

    def test_clean(self):
        self.assertTrue(all(self.gates().values()))

    def test_prompt_echo(self):
        self.run["resultJson"]["result"] = "Query: Reply PENNY-COMMS-PASS"
        self.assertFalse(self.gates()["exact_saved_response"])

    def test_failed_run(self):
        self.run.update(status="failed", exitCode=1)
        self.assertFalse(self.gates()["successful_execution"])

    def test_missing_result(self):
        self.run["resultJson"] = None
        self.assertFalse(self.gates()["exact_saved_response"])

    def test_wrong_model(self):
        self.agent["adapterConfig"]["model"] = "auto"
        self.assertFalse(self.gates()["local_configuration"])

    def test_quiet_disabled(self):
        self.agent["adapterConfig"]["quiet"] = False
        self.assertFalse(self.gates()["quiet_configuration"])

    def test_missing_reference(self):
        self.assertFalse(self.gates(approved=None)["approved_instruction_bytes"])

    def test_instruction_mismatch(self):
        self.assertFalse(self.gates(actual="other")["approved_instruction_bytes"])

    def test_parallel_dispatch(self):
        self.agent["runtimeConfig"]["heartbeat"]["maxConcurrentRuns"] = 2
        self.assertFalse(self.gates()["single_slot_manual_dispatch"])


if __name__ == "__main__":
    unittest.main()
