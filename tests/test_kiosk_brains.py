import json
import unittest
from unittest.mock import patch

from penny.runtime.kiosk_brains import BrainHealth, MODELS, probe


class BrainHealthTests(unittest.TestCase):
    @patch("penny.runtime.kiosk_brains.http.client.HTTPConnection")
    def test_fixed_read_only_endpoints(self, connection):
        response = connection.return_value.getresponse.return_value
        response.status = 200
        for spec in MODELS:
            response.read.return_value = json.dumps({"models":[
                {"name":spec[2],"digest":spec[3],"private":"not projected"}]}).encode()
            row = probe(spec)
            self.assertEqual(row["status"], "ready")
            self.assertNotIn("private", row)
            connection.assert_called_with("127.0.0.1",spec[1],timeout=2)
            connection.return_value.request.assert_called_with("GET","/api/ps")

    @patch("penny.runtime.kiosk_brains.http.client.HTTPConnection")
    def test_standby_mismatch_and_malformed(self, connection):
        response = connection.return_value.getresponse.return_value
        response.status = 200
        for data, expected in (({"models":[]},"standby"),
            ({"models":[{"name":MODELS[1][2],"digest":"wrong"}]},"mismatch"),
            ({"models":"bad"},"unknown")):
            response.read.return_value = json.dumps(data).encode()
            self.assertEqual(probe(MODELS[1])["status"],expected)

    @patch("penny.runtime.kiosk_brains.http.client.HTTPConnection",side_effect=OSError)
    def test_unreachable(self, connection):
        self.assertEqual(probe(MODELS[1])["status"],"unreachable")

    @patch("penny.runtime.kiosk_brains.time.time",return_value=100)
    def test_independent_staleness(self, clock):
        health = BrainHealth()
        health._rows = {"local":{"model":MODELS[0][2],"status":"ready","checked_at":95},
                        "mac":{"model":MODELS[1][2],"status":"ready","checked_at":70}}
        self.assertEqual(health.snapshot()["local"]["status"],"ready")
        self.assertEqual(health.snapshot()["mac"]["status"],"unknown")
