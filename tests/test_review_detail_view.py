"""Review detail rendering must retain asset links and closed-state behavior."""
import unittest

from penny_originals.owner_review import create_package
from penny_originals.review_detail_view import render_detail


class ReviewDetailTests(unittest.TestCase):
    def setUp(self):
        self.review = create_package("garden-r1", "<Garden>", "candidate.mp4",
                                     "sheet.jpg", "captions.srt", "report.json")

    def test_ready_review_shows_private_assets_and_owner_actions(self):
        page = render_detail(self.review, single=False)
        self.assertIn("&lt;Garden&gt;", page)
        self.assertIn('/asset/garden-r1/captions.srt', page)
        self.assertIn('/asset/garden-r1/report.json', page)
        self.assertIn('name="action" value="approve"', page)
        self.assertIn('name="action" value="regenerate"', page)

    def test_disapproved_review_is_a_tombstone_not_a_broken_video(self):
        self.review["state"] = "DISAPPROVED"
        page = render_detail(self.review, single=False)
        self.assertIn("Original sources are retained", page)
        self.assertNotIn("<video", page)
        self.assertNotIn('name="action"', page)

    def test_legacy_rejected_review_is_closed(self):
        self.review["state"] = "REJECTED"
        page = render_detail(self.review, single=False)
        self.assertNotIn('name="action"', page)
        self.assertIn("This review is closed", page)
