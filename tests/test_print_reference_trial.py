"""Check controlled FLUX trial parameters without GPU inference."""
from hashlib import sha256
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from unittest.mock import patch

from scripts.print_reference_fixture import SIZE, draw_fixture
from scripts.trial_print_reference import command_for, prompt_for, observe_idle


class PrintReferenceTests(TestCase):
    def test_pinned_command_uses_two_images_in_order(self):
        root = Path("/private/test")
        cmd = command_for("/env/mflux-generate-flux2-edit", "/model", root,
                          "test prompt", steps=28, seed=822801)
        self.assertEqual(cmd[cmd.index("--image-paths")+1:cmd.index("--prompt")],
                         [str(root/"composition.png"), str(root/"anchor.png")])
        self.assertEqual(cmd[cmd.index("--base-model")+1], "flux2-klein-base-4b")
        self.assertEqual(cmd[cmd.index("--width")+1], str(SIZE[0]))
        self.assertEqual(cmd[cmd.index("--height")+1], str(SIZE[1]))
        self.assertIn("--low-ram", cmd)
        for kwargs in ({"steps": 99, "seed": 1}, {"steps": 28, "seed": True}):
            with self.assertRaises(ValueError):
                command_for("cli", "model", root, "prompt", **kwargs)

    def test_prompt_prioritizes_identity_and_retains_action(self):
        job = {"characters": [{"id": "bot", "description": "Dome head",
                               "continuity": "Twin antennas"}]}
        prompt = prompt_for(job, {"characters": ["bot"], "prompt": "Water a sprout"})
        self.assertIn("Image 2 is the exact character design reference", prompt)
        self.assertIn("Water a sprout", prompt)
        self.assertIn("Dome head", prompt)
        self.assertIn("large empty white coloring areas", prompt)

    def test_competing_ollama_workload_refused(self):
        with patch("scripts.trial_print_reference.local_request",
                   return_value={"models": [{"name": "other"}]}), \
                patch("scripts.trial_print_reference.memory_sample") as sample:
            with self.assertRaises(RuntimeError):
                observe_idle()
            sample.assert_not_called()

    @skipUnless(find_spec("PIL"), "Existing Pillow environment required")
    def test_fixture_is_repeatable_and_not_overwritten(self):
        from PIL import Image
        with TemporaryDirectory() as temp:
            a, b = Path(temp)/"a.png", Path(temp)/"b.png"
            draw_fixture(a)
            draw_fixture(b)
            self.assertEqual(sha256(a.read_bytes()).digest(), sha256(b.read_bytes()).digest())
            with Image.open(a) as image:
                self.assertEqual(image.size, SIZE)
                self.assertEqual(set(image.convert("L").getdata()), {0, 255})
            with self.assertRaises(FileExistsError):
                draw_fixture(a)
