"""Synthetic scripture checker regressions; no real answer key in Git."""
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from penny.qc.p01_scripture_check import inspect_chapter, main, EDITION, URL, REFERENCE_URL


def raw(value):
    return json.dumps(value).encode("utf-8")


class P01Tests(unittest.TestCase):
    def setUp(self):
        self.source = "a" * 64
        self.chapter = dict(schema_version=1, kind="scripture-chapter", book="Genesis",
                            chapter=1, edition=dict(id=EDITION, source_url=URL),
                            source=dict(sha256=self.source, local_path="scripture/source/GEN01.htm"),
                            verses=[dict(ref=f"1:{n}", verse=n, text=f"Synthetic text {n}.")
                                    for n in range(1, 32)])
        results = []
        for row in self.chapter["verses"]:
            h = sha256(row["text"].encode()).hexdigest()
            results.append(dict(verse=row["verse"], passed=True,
                                reference_sha256=h, candidate_sha256=h))
        self.ref = raw(dict(edition="engwebp", reference_url=REFERENCE_URL,
                            reference_archive_sha256="b"*64, candidate_sha256="c"*64,
                            passed=31, total=31, failed_verses=[], results=results,
                            production_authorized=False))
        self.ref_digest = sha256(self.ref).hexdigest()

    def inspect(self):
        return inspect_chapter(raw(self.chapter), self.ref,
                               reference_sha256=self.ref_digest, source_sha256=self.source)

    def test_match_is_not_production_approval(self):
        result = self.inspect()
        self.assertEqual(result["status"], "passed")
        self.assertFalse(result["production_authorized"])
        self.assertEqual(result["candidate_sha256"], sha256(raw(self.chapter)).hexdigest())

    def test_changed_word_and_missing_verse(self):
        self.chapter["verses"][2]["text"] = "Changed text 3."
        del self.chapter["verses"][6]
        result = self.inspect()
        self.assertEqual(result["status"], "failed")
        self.assertIn("verse_text:3", result["findings"])
        self.assertIn("missing_verse:7", result["findings"])

    def test_whitespace_only_allowed(self):
        self.chapter["verses"][0]["text"] = "  Synthetic\ntext 1. "
        self.assertEqual(self.inspect()["status"], "passed")
        self.chapter["verses"][0]["text"] = "Synthetic text 1!"
        self.assertIn("verse_text:1", self.inspect()["findings"])

    def test_wrong_edition_order_and_source(self):
        self.chapter["edition"]["id"] = "wrong"
        self.chapter["source"]["sha256"] = "d"*64
        self.chapter["verses"].reverse()
        result = self.inspect()
        self.assertTrue({"edition", "source_identity", "verse_sequence"}.issubset(result["findings"]))

    def test_malformed_candidate_is_actionable_defect(self):
        for candidate in (b"", b"{", b'{"a":1,"a":2}', b'{"a":NaN}', b"\xff"):
            with self.subTest(candidate=candidate):
                result = inspect_chapter(candidate, self.ref,
                    reference_sha256=self.ref_digest, source_sha256=self.source)
                self.assertEqual(result["status"], "failed")
                self.assertEqual(result["findings"], ["invalid_candidate_json"])
                self.assertEqual(result["candidate_sha256"], sha256(candidate).hexdigest())
                self.assertFalse(result["production_authorized"])

    def test_unpaired_surrogate_is_verse_defect(self):
        self.chapter["verses"][2]["text"] = "\ud800"
        result = self.inspect()
        self.assertEqual(result["status"], "failed")
        self.assertIn("verse_text:3", result["findings"])

    def test_bad_reference_still_blocks_even_if_candidate_malformed(self):
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            inspect_chapter(b"{", self.ref + b" ",
                reference_sha256=self.ref_digest, source_sha256=self.source)

    def test_changed_reference_refused(self):
        self.ref += b" "
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            self.inspect()

    def run_cli(self, folder, source_bytes):
        # Use synthetic data and independent digest, never real answer keys.
        root = Path(folder)
        source = root / "GEN01.htm"
        candidate = root / "candidate.json"
        reference = root / "reference.json"
        output = root / "report.json"
        trusted_source = b"Approved source bytes"
        self.chapter["source"]["sha256"] = sha256(trusted_source).hexdigest()
        source.write_bytes(source_bytes)
        candidate.write_bytes(raw(self.chapter))
        reference.write_bytes(self.ref)
        args = ["p01", "--candidate", str(candidate), "--reference", str(reference),
                "--source", str(source), "--output", str(output),
                "--reference-sha256", self.ref_digest,
                "--source-sha256", sha256(trusted_source).hexdigest()]
        with patch("sys.argv", args), patch("builtins.print"):
            status = main()
        return status, output

    def test_cli_checks_actual_approved_source(self):
        with TemporaryDirectory() as folder:
            status, output = self.run_cli(folder, b"Approved source bytes")
            self.assertEqual(status, 0)
            report = json.loads(output.read_bytes())
            self.assertEqual(report["status"], "passed")
            self.assertFalse(report["production_authorized"])

    def test_cli_rejects_source_changed_despite_matching_declared_hash(self):
        with TemporaryDirectory() as folder, self.assertLogs(
                "penny.qc.p01_scripture_check", level="ERROR"):
            status, output = self.run_cli(folder, b"Changed source bytes")
            self.assertEqual(status, 2)
            self.assertFalse(output.exists())
