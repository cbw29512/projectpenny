"""Test restricted sticker rendering without a model or GPU."""
import json
import unittest
import xml.etree.ElementTree as ET
from penny.business.sticker_sheet import render_sticker_sheet


class StickerSheetTests(unittest.TestCase):
    def test_deterministic_branded_artifact(self):
        raw=json.dumps({"title":"Tiny wins","stickers":[
            {"lines":["One penny closer","to better hardware"],"palette":"copper"}]})
        svg=render_sticker_sheet(raw)
        self.assertEqual(svg,render_sticker_sheet(raw))
        root=ET.fromstring(svg)
        self.assertEqual(root.tag,"{http://www.w3.org/2000/svg}svg")
        self.assertIn("PENNY",svg)

    def test_markup_is_inert(self):
        raw=json.dumps({"title":"<script>","stickers":[
            {"lines":["<script>","A & B"],"palette":"ink"}]})
        root=ET.fromstring(render_sticker_sheet(raw))
        self.assertFalse(any(e.tag.endswith("script") for e in root.iter()))
        self.assertIn("<script>", "".join(root.itertext()))

    def test_invalid_spec_refused(self):
        for stickers in ([],[{"lines":["x"],"palette":"url(evil)"}],
                         [{"lines":["x"*25],"palette":"ink"}],
                         [{"lines":["x"],"palette":"ink","script":"evil"}],
                         [{"lines":["x"],"palette":"ink"}]*2):
            self.assertIsNone(render_sticker_sheet(json.dumps({"title":"x","stickers":stickers})))
        self.assertIsNone(render_sticker_sheet('{"title":"a","title":"b","stickers":[]}'))
