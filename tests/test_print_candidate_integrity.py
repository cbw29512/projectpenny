"""Ensure missing or stale original candidate sets fail before image decoding."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
from unittest import TestCase
from unittest.mock import patch
from scripts.verify_print_candidates import verify


class CandidateIntegrityTests(TestCase):
    def test_incomplete_candidate_set_is_rejected(self):
        # Avoid optional Pillow in the offline qualification runtime.
        from types import ModuleType
        import sys
        fake=ModuleType("PIL")
        fake.Image=object()
        with TemporaryDirectory() as tmp, patch.dict(sys.modules,{"PIL":fake}):
            root=Path(tmp)
            (root/"report.json").write_text(json.dumps({
                "schema":"penny.story-print-artwork/v1","job_sha256":"digest",
                "candidates":[]}))
            with patch("scripts.verify_print_candidates.load_job",
                       return_value=({"assets":[{"id":"page"}]},"digest")):
                with self.assertRaisesRegex(ValueError,"Incomplete"):
                    verify(root,"coloring_book",root)
