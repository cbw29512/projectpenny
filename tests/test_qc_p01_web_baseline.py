"""Synthetic independent prospective baseline regression cases."""
from hashlib import sha256
import unittest

from penny.qc.p01_web_baseline import inspect_baseline, HISTORICAL_SPEC, SOURCE, CANDIDATE
from penny.qc.p01_scripture_check import URL, EDITION
from test_qc_p01_scripture_check import P01Tests, raw


class WebBaselineTests(unittest.TestCase):
    def setUp(self):
        fixture = P01Tests()
        fixture.setUp()
        self.source = ("<div>"+"".join(
            f'<span class="verse" id="V{n}">{n}&#160;</span>Synthetic text {n}. '
            for n in range(1,32))+'</div><p class="f" id="FN1">Footnote</p>').encode()
        self.source_hash = sha256(self.source).hexdigest()
        self.chapter = fixture.chapter
        self.chapter["source"]["sha256"] = self.source_hash
        self.comparison = fixture.ref
        self.comparison_hash = fixture.ref_digest
        self.manifest = {
            "schema_version":1,"task":"P01","task_id":"t_15b3dc44",
            "spec_revision":HISTORICAL_SPEC,"book":"Genesis","chapter":1,
            "passage":"Genesis 1:1-31","verses_expected":31,"verses_extracted":31,
            "output":CANDIDATE,"source":{"url":URL,"local_snapshot":SOURCE,
            "sha256":self.source_hash},"edition":{"resolved_id":EDITION,
            "candidate":"WEB Protestant, ENGWEBP"},"footnotes":{"count":1,"ids":["FN1"]},
            "crossword_edition_reconciliation":{"status":"UNRESOLVED","reason":"Unavailable"}
        }

    def inspect(self):
        return inspect_baseline(raw(self.chapter),raw(self.manifest),self.source,
            self.comparison,source_sha256=self.source_hash,
            comparison_sha256=self.comparison_hash)

    def test_valid_baseline_does_not_certify_history_or_producer_execution(self):
        report = self.inspect()
        self.assertEqual(report["status"],"passed")
        for key in ("historical_crossword_reconciled","producer_test_execution_verified",
                    "production_authorized"):
            self.assertFalse(report[key])

    def test_manifest_mismatch_and_fabricated_historical_match(self):
        self.manifest["source"]["sha256"] = "0"*64
        self.manifest["crossword_edition_reconciliation"]["status"] = "RESOLVED"
        report = self.inspect()
        self.assertEqual(report["status"],"failed")
        self.assertIn("manifest:source",report["findings"])
        self.assertIn("manifest:historical_status",report["findings"])

    def test_exact_snapshot_text_is_stricter_than_normalized_hash(self):
        self.chapter["verses"][0]["text"] = "Synthetic  text 1."
        self.assertIn("source_exact_text:1",self.inspect()["findings"])

    def test_independent_reference_disagreement_blocks(self):
        self.source = self.source.replace(b"Synthetic text 1.",b"Different text 1.")
        self.source_hash = sha256(self.source).hexdigest()
        self.chapter["source"]["sha256"] = self.source_hash
        with self.assertRaisesRegex(ValueError,"disagree"):
            self.inspect()

    def test_changed_source_digest_blocks(self):
        self.source += b" "
        with self.assertRaisesRegex(ValueError,"source differs"):
            self.inspect()


if __name__ == "__main__":
    unittest.main()
