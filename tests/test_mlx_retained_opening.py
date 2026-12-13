"""Private retained artwork cannot bypass complete review or exact narration."""
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from scripts.mlx_retained_opening import retained
from scripts.prepare_retained_mpt_opening import prepare


class RetainedOpeningTests(TestCase):
    def test_incomplete_batch_stops_before_selection(self):
        with TemporaryDirectory() as tmp, \
             patch("scripts.mlx_retained_opening.compile_repairs",
                   return_value={"plan_sha256":"p","anchor_sha256":"a","shots":[]}), \
             patch("scripts.mlx_retained_opening.read_json",return_value={
                 "schema":"penny.private-mlx-opening/v1","plan_sha256":"p",
                 "anchor_sha256":"a","all_candidates_selected":False}), \
             patch("scripts.mlx_retained_opening.selected") as select:
            with self.assertRaises(ValueError):
                retained("p","o","r",tmp,retained_shot="02",
                         retained_first="f",retained_second="s")
            select.assert_not_called()

    def test_staging_preserves_exact_audio_and_timing(self):
        def digest(raw):
            return sha256(raw).hexdigest()
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            old=root/"old"
            (old/"speech").mkdir(parents=True)
            (old/"speech/narration.wav").write_bytes(b"voice")
            (old/"script.json").write_text('["words"]')
            prep=b'{"schema":"penny.private-opening-assembly/v1"}'
            (old/"report.json").write_bytes(prep)
            (root/"report.json").write_text("{}")
            decision={"action":"retain_candidate","sha256":digest(b"new")}
            edit={"fps":30,"duration_ms":1000,"plan_sha256":"p",
                  "audio_sha256":digest(b"voice"),"caption_sha256":"c",
                  "subtitle_report_sha256":"s","prepared_report_sha256":digest(prep),
                  "shots":[{"shot":"02","frames":30,"image":"old","image_sha256":"old"}]}
            (root/"edit.json").write_text(json.dumps(edit))
            new={**edit,"shots":[{**edit["shots"][0],"image":"new",
                                  "image_sha256":digest(b"new")}]}
            with patch("scripts.prepare_retained_mpt_opening.retained",
                       return_value=[("02",b"new",decision)]), \
                 patch("scripts.prepare_retained_mpt_opening.build",side_effect=[edit,new]):
                result=prepare("p","o","r",root,old,"t",root/"edit.json",root/"out",
                               retained_shot="02",retained_first="f",retained_second="s")
                self.assertEqual((root/"out/speech/narration.wav").read_bytes(),b"voice")
                self.assertEqual((root/"out/01-02-1.png").read_bytes(),b"new")
                self.assertTrue(result["private_visual_retained"])
                self.assertFalse(result["native_accepted"])
                self.assertFalse(result["publication_authorized"])
