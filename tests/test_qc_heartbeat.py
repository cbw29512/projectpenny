import unittest
from penny.qc.common import ValidationLimits
from penny.qc.heartbeat import validate_heartbeat

LIMITS = ValidationLimits(100000, 10, 20000, 50000, 10, 10, 10, 10, 10, 1000, 240)
BASE={"schema":"penny-qc-worker/v1", "worker_id":"nucbox-qc", "status":"ready",
      "checked_at":1000, "model":"qwen3:14b", "model_digest":"a"*64,
      "queue_depth":0, "current_review_id":None, "last_success_at":None,
      "last_error_code":None}


class HeartbeatTests(unittest.TestCase):
    def test_valid_idle_heartbeat(self):
        self.assertEqual(validate_heartbeat(BASE, limits=LIMITS, now=1000)["status"], "ready")

    def test_running_requires_review_id(self):
        row=BASE|{"status":"running"}
        with self.assertRaisesRegex(ValueError, "identify its review"):
            validate_heartbeat(row, limits=LIMITS, now=1000)

    def test_failed_requires_error_code(self):
        row=BASE|{"status":"failed"}
        with self.assertRaisesRegex(ValueError, "error code"):
            validate_heartbeat(row, limits=LIMITS, now=1000)

    def test_boolean_queue_depth_rejected(self):
        row=BASE|{"queue_depth":True}
        with self.assertRaises(ValueError):
            validate_heartbeat(row, limits=LIMITS, now=1000)

    def test_future_heartbeat_rejected(self):
        row=BASE|{"checked_at":1001}
        with self.assertRaises(ValueError):
            validate_heartbeat(row, limits=LIMITS, now=1000)


if __name__ == "__main__":
    unittest.main()
