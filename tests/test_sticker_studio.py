"""Versioned vector studio and deterministic private packaging."""
import io
import json
import unittest
from hashlib import sha256
from zipfile import ZipFile
from xml.etree import ElementTree as ET

from penny.business.sticker_studio import SCHEMA, render_collection
from penny.business.sticker_studio_package import package_collection
from penny.business.sticker_studio_styles import PALETTES, SHAPES, MOTIFS, FONTS
from penny.business.sticker_sheet import render_sticker_sheet


def spec(**changes):
    return json.dumps({"schema": SCHEMA, "title": "Studio tests", "stickers": [
        {"lines": ["A & B", "<script>"], "palette": "copper", "shape": "shield",
         "motif": "chip", "font": "bold"} | changes]})


class StudioTests(unittest.TestCase):
    def test_all_style_choices(self):
        for field, choices in (("palette", PALETTES), ("shape", SHAPES),
                               ("motif", MOTIFS), ("font", FONTS)):
            for choice in choices:
                raw = spec(**{field: choice})
                result = render_collection(raw)
                self.assertEqual(result, render_collection(raw))
                self.assertFalse(result["commercial_release_authorized"])
                for svg in (result["sheet"], *result["stickers"]):
                    root = ET.fromstring(svg)
                    self.assertIn("PENNY", "".join(root.itertext()))
                    self.assertIn("<script>", "".join(root.itertext()))
                    self.assertFalse(any(e.tag.endswith("script") for e in root.iter()))
                    self.assertFalse(any("href" in k or k.startswith("on")
                                         for e in root.iter() for k in e.attrib))

    def test_strict_schema(self):
        for raw in (spec(shape="url(evil)"), spec(font="custom"), spec(motif=[]),
                    spec(lines=["same", "SAME"]), spec(lines=["x"*23]),
                    spec(lines=["A\x7f"]), spec(extra="bad"),
                    '{"schema":"x","schema":"y"}'):
            self.assertIsNone(render_collection(raw))
        self.assertIsNone(render_collection(json.dumps(
            {"title": "Legacy", "stickers": [{"lines": ["x"], "palette": "ink"}]})))

    def test_package(self):
        result = package_collection(spec())
        self.assertEqual(result, package_collection(spec()))
        self.assertEqual(result["sha256"], sha256(result["content"]).hexdigest())
        with ZipFile(io.BytesIO(result["content"])) as archive:
            self.assertEqual(set(archive.namelist()),
                             {"preview.svg", "stickers/penny-01.svg", "manifest.json"})
            manifest = json.loads(archive.read("manifest.json"))
            self.assertFalse(manifest["commercial_release_authorized"])
            for entry in manifest["files"]:
                data = archive.read(entry["name"])
                self.assertEqual(sha256(data).hexdigest(), entry["sha256"])
                self.assertEqual(len(data), entry["bytes"])

    def test_existing_production_artifact_digest_preserved(self):
        raw = json.dumps({"title": "Penny's Original Sticker Collection", "stickers": [
            {"lines": ["DREAM BIG", "NO FEAR", "JUST DO"], "palette": "copper"},
            {"lines": ["GRIND HARD", "STAY CUTE", "EARN IT"], "palette": "plum"},
            {"lines": ["SMASH GOALS", "NO FOMO", "PENNY'S WAY"], "palette": "ink"},
            {"lines": ["IDEAS MATTER", "ACTION TALKS", "NO SH*T"], "palette": "copper"},
            {"lines": ["HUSTLE SMART", "STAY OPTIMISTIC", "NO REGRETS"], "palette": "plum"},
            {"lines": ["BUILD SOMETHING", "LEARN EVERY DAY", "NO SHORTCUTS"], "palette": "ink"}]})
        self.assertEqual(sha256(render_sticker_sheet(raw).encode()).hexdigest(),
                         "c40502bd759f0d4d1f7267a7edfc02fc28f2010a81b26b110af72ba3e4589462")
