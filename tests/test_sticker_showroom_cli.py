"""Operator showroom commands require review and preserve release separation."""
import io
import json
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch, Mock
from uuid import uuid4

from penny.runtime.sticker_showroom_cli import main

MODULE = "penny.runtime.sticker_showroom_cli"


class ShowroomCliTests(unittest.TestCase):
    def setUp(self):
        self.task, self.reviewer, self.preview = (uuid4() for _ in range(3))
        self.digest = "a" * 64
        self.args = ["--config", "unused", "approve-preview", str(self.task),
                     "--artifact-sha256", self.digest, "--title", "Penny stickers",
                     "--excerpt-file", "excerpt", "--source-ref", "test-preview",
                     "--expires-at", "1800000000", "--reviewer-id", str(self.reviewer),
                     "--evidence-ref", "private:review", "--evidence-file", "evidence"]

    def test_confirmation_required_before_connection(self):
        with patch(MODULE + ".load_config") as config:
            self.assertEqual(main(self.args), 1)
            config.assert_not_called()

    def test_digest_mismatch_blocks_approval(self):
        with patch(MODULE + ".load_config"), \
             patch(MODULE + ".inspect_private", return_value={
                 "status": "private_prototype", "quality_status": "unreviewed",
                 "artifact": {"content_sha256": "b" * 64}}), \
             patch(MODULE + ".approve") as approve:
            self.assertEqual(main(self.args + ["--confirm"]), 1)
            approve.assert_not_called()

    def test_exact_excerpt_not_artwork_is_passed_to_approval(self):
        with patch(MODULE + ".load_config"), \
             patch(MODULE + ".inspect_private", return_value={
                 "status": "private_prototype", "quality_status": "unreviewed",
                 "artifact": {"content_sha256": self.digest, "content": "PRIVATE"}}), \
             patch(MODULE + ".read_private_file", return_value=b"Reviewed excerpt\n"), \
             patch(MODULE + ".read_evidence", return_value=b"review evidence"), \
             patch(MODULE + ".approve", return_value=Mock(entry_id=self.preview, replayed=False)) as approve, \
             redirect_stdout(io.StringIO()) as output:
            self.assertEqual(main(self.args + ["--confirm"]), 0)
            self.assertEqual(approve.call_args.kwargs["preview_text"], "Reviewed excerpt\n")
            self.assertEqual(approve.call_args.kwargs["artifact_sha256"], self.digest)
            data = json.loads(output.getvalue())
            self.assertFalse(data["public_delivery_authorized"])
            self.assertFalse(data["commercial_release_authorized"])
            self.assertNotIn("PRIVATE", output.getvalue())
