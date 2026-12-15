"""Owner feedback remains distinct from objective rendering evidence."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from test_compare_print_reference import fixture
from scripts.print_reference_feedback import capture, lesson, CRITERIA


class ReferenceFeedbackTests(TestCase):
    def test_missing_then_exact_feedback(self):
        with TemporaryDirectory() as temp:
            root = Path(temp).resolve()/"trial"
            fixture(root, 28, 1400)
            root.chmod(0o700)
            self.assertIsNone(lesson(root)["owner_feedback"])
            grades = {name: "pass" for name in CRITERIA}
            grades["identity"] = "fail"
            kwargs = {"candidate_sha256": sha256(b"28").hexdigest(),
                      "grades": grades, "note": "Wrong robot identity"}
            row = capture(root, **kwargs)
            self.assertEqual(lesson(root)["owner_feedback"], row)
            self.assertEqual(capture(root, **kwargs), row)
            self.assertFalse(row["publication_authorized"])
            with self.assertRaises(ValueError):
                capture(root, **{**kwargs, "note": "Different verdict"})
            self.assertEqual(lesson(root)["owner_feedback"], row)

    def test_reject_wrong_hash_and_incomplete_grades(self):
        with TemporaryDirectory() as temp:
            root = Path(temp).resolve()/"trial"
            fixture(root, 28, 1400)
            root.chmod(0o700)
            with self.assertRaises(ValueError):
                capture(root, candidate_sha256="a"*64,
                        grades={name: "pass" for name in CRITERIA}, note="Mismatch")
            with self.assertRaises(ValueError):
                capture(root, candidate_sha256=sha256(b"28").hexdigest(),
                        grades={"identity": "pass"}, note="Incomplete")
            self.assertIsNone(lesson(root)["owner_feedback"])

    def test_modified_candidate_cannot_reuse_feedback(self):
        with TemporaryDirectory() as temp:
            root = Path(temp).resolve()/"trial"
            fixture(root, 28, 1400)
            root.chmod(0o700)
            capture(root, candidate_sha256=sha256(b"28").hexdigest(),
                    grades={name: "uncertain" for name in CRITERIA}, note="Inspect later")
            (root/"candidate.png").write_bytes(b"changed")
            with self.assertRaises(ValueError):
                lesson(root)
