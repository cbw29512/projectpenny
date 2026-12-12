"""Check exact input identity and packet-hash interpretation."""
import unittest
from hashlib import sha256
from unittest.mock import patch
from scripts.remux_timed_subtitles import require_digest,stream_hashes

class CaptionRemuxTests(unittest.TestCase):
    def test_digest(self):
        require_digest(b"sample",sha256(b"sample").hexdigest())
        with self.assertRaises(ValueError):
            require_digest(b"changed",sha256(b"sample").hexdigest())

    def test_encoded_stream_hashes(self):
        raw=("0,v,SHA256="+"a"*64+"\n1,a,SHA256="+"b"*64+"\n").encode()
        with patch("scripts.remux_timed_subtitles.subprocess.check_output",return_value=raw):
            self.assertEqual(len(stream_hashes("/usr/bin/ffmpeg","preview.mp4")),2)
        with patch("scripts.remux_timed_subtitles.subprocess.check_output",return_value=b"missing"):
            with self.assertRaises(ValueError):
                stream_hashes("/usr/bin/ffmpeg","preview.mp4")
