"""Exercise all tracked playbooks and existing producer context schema."""
from pathlib import Path
import subprocess
import unittest

from scripts.compile_playbook_references import FAMILIES, compile_references, producer_section
from penny.qc.production_reference_context import parse_reference_context, render_reference_context

ROOT = Path(__file__).resolve().parents[1]


class PlaybookReferencesTests(unittest.TestCase):
    def test_all_actual_manuals_have_distinct_roles(self):
        for family, name in FAMILIES.items():
            with self.subTest(family=family):
                raw = (ROOT/"docs/profiles/playbooks"/name).read_bytes()
                excerpt = producer_section(raw)
                self.assertTrue(excerpt)
                self.assertNotIn("## QC", excerpt)
                self.assertNotIn("## Definition-of-done", excerpt)

    def test_exact_revision_compiles_existing_context(self):
        revision = subprocess.check_output(
            ["git", "-C", str(ROOT), "rev-parse", "HEAD"]).decode().strip()
        row = compile_references(ROOT, revision, ["bible", "web"],
            task_id="arcade", contract_id="puzzles", contract_version="2")
        scope = parse_reference_context(row, task_id="arcade",
            contract_id="puzzles", contract_version="2")
        prompt = render_reference_context(scope)
        self.assertIn("playbook:bible", prompt)
        self.assertIn("playbook:web", prompt)
        self.assertNotIn("## QC", prompt)
        self.assertTrue(all(r["source_version"] == revision for r in row["references"]))
        for families in (["../secret"], ["web", "web"], []):
            with self.assertRaises(ValueError):
                compile_references(ROOT, revision, families, task_id="arcade",
                    contract_id="puzzles", contract_version="2")

    def test_malformed_sections_refused(self):
        for raw in (b"## Penny\ntext", b"## Penny\n\n## QC\nreview",
                    b"## Penny\nwork\n## QC\nreview\n## QC\nagain",
                    b"  ## Penny\nwork\n## QC\nreview"):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                producer_section(raw)
