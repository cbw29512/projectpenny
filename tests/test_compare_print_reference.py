"""Compare exact retained inputs without GPU inference or fabricated approval."""
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from scripts.compare_print_reference import compare, inspect
from scripts.trial_print_reference import command_for, STEPS
from scripts.trial_print_anchor_only import inputs, PROMPT, SPATIAL_PROMPT


def fixture(root, steps, elapsed, *, anchor=b"same anchor", prompt="same prompt"):
    root.mkdir()
    def save(name, data):
        (root/name).write_bytes(data)
        return sha256(data).hexdigest()
    trial = {"schema": "penny.print-reference-trial/v1",
             "job_sha256": "a"*64, "source_report_sha256": "b"*64,
             "composition_sha256": save("composition.png", b"same scene"),
             "anchor_sha256": save("anchor.png", anchor),
             "anchor_status": "synthetic_test_fixture", "asset": "water-line",
             "model": "same model", "revision": "same revision", "mflux": "0.24.0",
             "seed": 822801, "steps": steps, "owner_approved": False,
             "command": command_for("cli", "model", root, prompt, steps=steps, seed=822801)}
    result = {"schema": "penny.print-reference-result/v1",
              "trial_sha256": save("trial.json", json.dumps(trial).encode()),
              "candidate_sha256": save("candidate.png", str(steps).encode()),
              "preview_sha256": save("preview.jpg", b"preview"),
              "asset": "water-line", "elapsed_seconds": elapsed,
              "mid_gray_percent": 10, "state": "awaiting_owner",
              "owner_approved": False, "publication_authorized": False}
    save("result.json", json.dumps(result).encode())


class ComparisonTests(TestCase):
    def test_supported_steps(self):
        self.assertEqual(STEPS, (8, 12, 16, 20, 28, 50))
        for steps in STEPS:
            cmd = command_for("cli", "model", Path("/tmp/test"), "prompt",
                              steps=steps, seed=1)
            self.assertEqual(cmd[cmd.index("--steps")+1], str(steps))

    def test_exact_comparison_does_not_claim_quality(self):
        with TemporaryDirectory() as temp:
            a, b = Path(temp)/"a", Path(temp)/"b"
            fixture(a, 28, 1400)
            fixture(b, 12, 600)
            result = compare(a, b)
            self.assertEqual(result["speed_ratio"], 2.333)
            self.assertEqual(result["quality"], "awaiting_owner")
            self.assertFalse(result["owner_approved"])

    def test_reject_changed_anchor_or_prompt(self):
        with TemporaryDirectory() as temp:
            a, b, c = (Path(temp)/name for name in ("a", "b", "c"))
            fixture(a, 28, 1400)
            fixture(b, 12, 600, anchor=b"different anchor")
            fixture(c, 12, 600, prompt="different prompt")
            for other in (b, c):
                with self.assertRaises(ValueError):
                    compare(a, other)

    def test_anchor_only_command_and_prior_identity(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)/"prior"
            fixture(root, 28, 1400)
            trial, result = inputs(root, "same model", "same revision")
            self.assertEqual(trial["anchor_sha256"], sha256(b"same anchor").hexdigest())
            self.assertFalse(result["owner_approved"])
            cmd = command_for("cli", "model", Path(temp)/"next", PROMPT,
                              steps=28, seed=822801, anchor_only=True)
            self.assertEqual(cmd[cmd.index("--image-paths")+1:cmd.index("--prompt")],
                             [str(Path(temp)/"next"/"anchor.png")])
            self.assertIn("right-hand watering can", PROMPT)
            with self.assertRaises(ValueError):
                inputs(root, "different model", "same revision")

    def test_spatial_prompt_requires_original_single_reference(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)/"prior"
            fixture(root, 28, 1400, prompt=PROMPT)
            with self.assertRaises(ValueError):
                inputs(root, "same model", "same revision", spatial=True)
            path = root/"trial.json"
            trial = json.loads(path.read_bytes())
            trial["reference_mode"] = "anchor_only"
            trial["command"] = command_for("cli", "model", root, PROMPT,
                                         steps=28, seed=822801, anchor_only=True)
            path.write_text(json.dumps(trial))
            path = root/"result.json"
            result = json.loads(path.read_bytes())
            result["trial_sha256"] = sha256((root/"trial.json").read_bytes()).hexdigest()
            path.write_text(json.dumps(result))
            inputs(root, "same model", "same revision", spatial=True)
            self.assertIn("LEFT side of the picture", SPATIAL_PROMPT)
            self.assertIn("RIGHT side of the picture", SPATIAL_PROMPT)
            self.assertIn("droplets falling onto the sprout", SPATIAL_PROMPT)

    def test_mixed_reference_modes_not_step_comparable(self):
        with TemporaryDirectory() as temp:
            a, b = Path(temp)/"a", Path(temp)/"b"
            fixture(a, 28, 1400)
            fixture(b, 12, 600)
            trial_path = b/"trial.json"
            trial = json.loads(trial_path.read_bytes())
            trial["reference_mode"] = "anchor_only"
            trial_path.write_text(json.dumps(trial))
            result_path = b/"result.json"
            result = json.loads(result_path.read_bytes())
            result["trial_sha256"] = sha256(trial_path.read_bytes()).hexdigest()
            result_path.write_text(json.dumps(result))
            with self.assertRaises(ValueError):
                compare(a, b)

    def test_tampered_preview_refused(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)/"a"
            fixture(root, 28, 1400)
            (root/"preview.jpg").write_bytes(b"changed")
            with self.assertRaises(ValueError):
                inspect(root)
