"""Pinned downloader never replaces existing weights or publishes a bad digest."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock

from scripts.install_reference_models import install_one


class ReferenceModelInstallTests(TestCase):
    def test_verified_publication_and_reuse(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            raw=b"fixture"
            row=("diffusion_models","test.safetensors","repo","revision",sha256(raw).hexdigest())
            def download(args,**kwargs):
                Path(args[args.index("--output")+1]).write_bytes(raw)
            install_one(root,row,download=download)
            target=root/row[0]/row[1]
            self.assertEqual(target.read_bytes(),raw)
            mock=Mock()
            install_one(root,row,download=mock)
            mock.assert_not_called()
            target.write_bytes(b"foreign")
            with self.assertRaises(ValueError):
                install_one(root,row,download=mock)
            self.assertEqual(target.read_bytes(),b"foreign")

    def test_invalid_download_not_published(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            row=("vae","test.safetensors","repo","rev",sha256(b"good").hexdigest())
            def download(args,**kwargs):
                Path(args[args.index("--output")+1]).write_bytes(b"bad")
            with self.assertRaises(ValueError):
                install_one(root,row,download=download)
            self.assertFalse((root/row[0]/row[1]).exists())
