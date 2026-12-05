"""Independent profile gateway state tests, no host services called."""
import unittest
from pathlib import Path
from unittest.mock import patch, Mock
from penny.qc.agent_gateway_transport import (
    classify_gateway, probe_gateway, validate_agent_gateways,
)


class AgentGatewayTests(unittest.TestCase):
    def test_known_multiplexer_status(self):
        self.assertEqual(classify_gateway(
            "✓ Gateway is running via the default-profile multiplexer\n", 0), "online")
        self.assertEqual(classify_gateway("parked (hermes -p qc gateway start)", 0), "parked")
        self.assertEqual(classify_gateway("✗ Gateway is not running", 1), "down")
        self.assertEqual(classify_gateway("Other profiles: default PID 8325", 0), "unknown")

    def test_failed_command_cannot_report_online(self):
        self.assertEqual(classify_gateway(
            "✓ Gateway is running via the default-profile multiplexer\n", 1), "unknown")

    def test_fixed_command_scope(self):
        reply = Mock(stdout=b"Gateway is running via the default-profile multiplexer",
                     stderr=b"", returncode=0)
        with patch("subprocess.run", return_value=reply) as call:
            self.assertEqual(probe_gateway("qc", Path("/example"))["state"], "online")
        self.assertEqual(call.call_args.args[0], ["/example/.local/bin/qc", "gateway", "status"])
        self.assertEqual(call.call_args.kwargs["timeout"], 3)

    def test_timeout_unknown_not_down(self):
        with patch("subprocess.run", side_effect=TimeoutError):
            self.assertEqual(probe_gateway("qc", Path("/example"))["state"], "unknown")

    def test_exact_fields_and_source_time(self):
        row = {"penny": {"state": "online", "checked_at": 100},
               "qc": {"state": "parked", "checked_at": 99}}
        self.assertEqual(validate_agent_gateways(row, 1000), row)
        self.assertIsNone(validate_agent_gateways({**row, "other": {}}, 100))
        self.assertIsNone(validate_agent_gateways({**row, "qc": {"state": "online",
                                                                "checked_at": 200}}, 100))
