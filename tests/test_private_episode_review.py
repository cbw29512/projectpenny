"""No final frame review may run on an incomplete or mismatched episode."""
from unittest import TestCase
from unittest.mock import patch
from tempfile import TemporaryDirectory
from scripts.review_private_episode import review

class PrivateEpisodeReviewTests(TestCase):
    def test_incomplete_final_stops_before_observer(self):
        with TemporaryDirectory() as tmp, \
             patch("scripts.review_private_episode.read",return_value={"schema":"wrong"}), \
             patch("scripts.review_private_episode.observe") as observe:
            with self.assertRaises(ValueError):
                review(tmp,"map","a"*64,tmp,apply=True)
            observe.assert_not_called()
