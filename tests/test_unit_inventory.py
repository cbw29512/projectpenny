"""Synthetic manager listings; never start, stop or inspect real host services."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from penny.runtime.unit_inventory import inventory


class UnitInventoryTests(unittest.TestCase):
    def run_inventory(self, user_active="", user_files="", system_active="",
                      system_files="", failure=False):
        outputs = [SimpleNamespace(returncode=0, stdout=s) for s in
                   (user_active, user_files, system_active, system_files)]
        if failure:
            outputs[2].returncode = 1
        with patch("penny.runtime.unit_inventory.subprocess.run",
                   side_effect=outputs) as run:
            state = inventory()
            self.assertTrue(all("list-units" in c.args[0] or
                                "list-unit-files" in c.args[0] for c in run.call_args_list))
            return state

    def test_one_isolated_service_and_timer_not_duplicate(self):
        state = self.run_inventory(
            user_files="penny-inference.timer disabled enabled\n",
            system_active="penny-isolated-inference.service loaded active running Worker\n",
            system_files="penny-isolated-inference.timer enabled enabled\n")
        self.assertEqual(state["status"], "no_known_overlap")
        self.assertEqual(state["overlaps"], [])

    def test_disabled_but_running_legacy_conflicts(self):
        state = self.run_inventory(
            user_active="penny-inference.service loaded active running Worker\n",
            user_files="penny-inference.timer disabled enabled\n",
            system_files="penny-isolated-inference.timer enabled enabled\n")
        self.assertEqual(state["status"], "overlap_detected")
        self.assertEqual(state["overlaps"], [
            {"lane": "inference", "instances": ["user:legacy", "system:isolated"]}])

    def test_same_profile_across_managers_conflicts(self):
        state = self.run_inventory(
            user_files="penny-isolated-learning.timer enabled enabled\n",
            system_files="penny-isolated-learning.timer enabled enabled\n")
        self.assertEqual(state["overlaps"][0]["instances"], ["user:isolated", "system:isolated"])

    def test_unavailable_is_not_clean(self):
        state = self.run_inventory(failure=True)
        self.assertEqual(state["status"], "unavailable")

    def test_unrecognized_active_units_require_review(self):
        state = self.run_inventory(
            user_active="penny-kiosk.service loaded active running Display\n")
        self.assertEqual(state["status"], "review_required")
        self.assertEqual(state["review_units"], ["user:penny-kiosk.service"])

    def test_malformed_inventory_fails_closed(self):
        # User collection fails on the first listing; the next responses are
        # consumed by system collection. The aggregate must remain unavailable.
        state = self.run_inventory(user_active="penny-inference.timer loaded strange waiting Timer\n")
        self.assertEqual(state["status"], "unavailable")
