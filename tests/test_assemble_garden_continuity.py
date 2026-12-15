"""Assembly must revalidate completed scene evidence before using PDF tools."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from scripts.assemble_garden_continuity import verified_rows, assemble
from scripts.plan_garden_continuity import plan_from
from scripts.run_garden_continuity import execute
from test_garden_continuity import inputs, fake_render


class AssemblyTests(TestCase):
    def test_exact_manifest_and_scene_order(self):
        with TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            water, job, evidence, trial, result = inputs(root)
            plan = plan_from(job, trial["job_sha256"], evidence, trial, result)
            output = root/"batch"
            report = execute(plan, water, root, "model", output, renderer=fake_render)
            rows, digest = verified_rows(output, plan, water)
            self.assertEqual(rows, report["scenes"])
            self.assertEqual(len(digest), 64)
            self.assertEqual([r["page"] for r in rows], [1,2,3])
            path = output/"result.json"
            report["scenes"].reverse()
            path.write_text(json.dumps(report))
            with self.assertRaises(ValueError):
                verified_rows(output, plan, water)

    def test_modified_artwork_and_partial_batch_refused(self):
        with TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            water, job, evidence, trial, result = inputs(root)
            plan = plan_from(job, trial["job_sha256"], evidence, trial, result)
            output = root/"batch"
            execute(plan, water, root, "model", output, renderer=fake_render)
            (output/"bloom-line"/"candidate.png").write_bytes(b"changed")
            with self.assertRaises(ValueError):
                verified_rows(output, plan, water)
            (output/"result.json").unlink()
            with self.assertRaises(FileNotFoundError):
                verified_rows(output, plan, water)
