"""Exercise deterministic layers and exact retained master geometry."""
from hashlib import sha256
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

from scripts.garden_pose import POSES, SEED, character, background, foreground, composite
from scripts.print_reference_fixture import draw_fixture, SIZE
from scripts.trial_garden_pose import build


class GardenPoseTests(TestCase):
    def test_planting_hand_reaches_seed_not_torso(self):
        x,y = POSES["plant"]["hand"]
        self.assertGreater(x-46,618)
        self.assertLessEqual(abs(SEED[0]-x),46)
        self.assertLess(SEED[1]-y,80)
        self.assertLess(x+46,SIZE[0])

    @skipUnless(find_spec("PIL"),"Existing Pillow environment required")
    def test_unchanged_head_torso_legs_and_watering_can(self):
        from PIL import Image
        rest,plant = character("rest"),character("plant")
        for box in ((280,115,616,462),(352,540,545,666),
                    (270,755,627,968),(34,603,274,768)):
            self.assertEqual(rest.crop(box).tobytes(),plant.crop(box).tobytes())
        self.assertNotEqual(rest.tobytes(),plant.tobytes())
        self.assertEqual(plant.getpixel((0,0))[3],0)
        image = composite(background(),plant,foreground())
        self.assertEqual(image.size,SIZE)
        self.assertEqual(image.mode,"RGB")
        self.assertEqual(set(image.convert("L").getdata()),{0,255})
        white = Image.new("RGBA",SIZE,"white")
        neutral = Image.alpha_composite(white,rest).convert("RGB")
        with TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            anchor = root/"anchor.png"
            draw_fixture(anchor)
            with Image.open(anchor) as original:
                self.assertEqual(original.tobytes(),neutral.tobytes())
            before = sha256(anchor.read_bytes()).hexdigest()
            row = build(anchor,root/"trial")
            self.assertFalse(row["inference_used"])
            self.assertFalse(row["owner_approved"])
            for name,digest in row["files"].items():
                self.assertEqual(sha256((root/"trial"/name).read_bytes()).hexdigest(),digest)
            self.assertEqual(sha256(anchor.read_bytes()).hexdigest(),before)
            with self.assertRaises(FileExistsError):
                build(anchor,root/"trial")
