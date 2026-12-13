"""Install only the pinned public Comfy-Org reference-edit weights, explicitly."""
import argparse
from hashlib import sha256
import logging
import os
from pathlib import Path
import shutil
import stat
import subprocess

logger=logging.getLogger(__name__)
MODELS=(
    ("diffusion_models","qwen_image_edit_2511_fp8mixed.safetensors",
     "Qwen-Image-Edit","c086a97710d5d03491dc4ff0bd4a51fc3b49fae2",
     "c9fdc158e46d3b61ef75f21ae866ca2fe808bf4a53643120d1c1e87c19280a4e"),
    ("text_encoders","qwen_2.5_vl_7b_fp8_scaled.safetensors",
     "Qwen-Image","25608066f9bf5cdc28020836ce9549587053f346",
     "cb5636d852a0ea6a9075ab1bef496c0db7aef13c02350571e388aea959c5c0b4"),
    ("vae","qwen_image_vae.safetensors",
     "Qwen-Image","1f12b17be14c89b026c51a91d67c32f84bb047bc",
     "a70580f0213e67967ee9c95f05bb400e8fb08307e017a924bf3441223e023d1f"),
)


def digest(path):
    try:
        h=sha256()
        with path.open("rb") as src:
            for chunk in iter(lambda:src.read(8*1024*1024),b""):
                h.update(chunk)
        return h.hexdigest()
    except Exception:
        logger.exception("Model checksum read failed")
        raise


def safe_file(path):
    if os.path.lexists(path):
        info=path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid() or info.st_nlink!=1:
            raise ValueError("Unsafe existing model or partial file")
        return True
    return False


def install_one(root, row, *, download=subprocess.run):
    try:
        folder,name,repo,revision,expected=row
        target=root/folder/name
        if target.parent.resolve()!=target.parent:
            raise ValueError("Unexpected model directory")
        target.parent.mkdir(exist_ok=True)
        if safe_file(target):
            if digest(target)!=expected:
                raise ValueError("Existing model differs; refusing replacement")
            logger.info("Already verified: %s",name)
            return
        partial=target.with_name("."+name+".part")
        exists=safe_file(partial)
        if not exists or digest(partial)!=expected:
            url=f"https://huggingface.co/Comfy-Org/{repo}/resolve/{revision}/split_files/{folder}/{name}"
            logger.info("Downloading pinned model: %s",name)
            args=["/usr/bin/curl","--fail","--location","--proto","=https",
                  "--proto-redir","=https","--retry","3","--connect-timeout","30",
                  "--continue-at","-","--output",str(partial),url]
            download(args,check=True)
        if not safe_file(partial) or digest(partial)!=expected:
            raise ValueError("Model download checksum differs; partial retained")
        # Atomic no-overwrite publication on the same filesystem.
        os.link(partial,target)
        partial.unlink()
        logger.info("Verified and installed: %s",name)
    except Exception:
        logger.exception("Pinned model installation stopped")
        raise


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("comfy",type=Path)
    args=parser.parse_args()
    try:
        root=(args.comfy.resolve(strict=True)/"models")
        if root.resolve(strict=True)!=root or not root.is_dir():
            raise ValueError("Existing canonical ComfyUI models directory required")
        if any(not (root/r[0]/r[1]).is_file() for r in MODELS):
            if shutil.disk_usage(root).free<35_000_000_000:
                raise ValueError("Require 35 GB free before downloading model set")
        os.umask(0o077)
        for row in MODELS:
            install_one(root,row)
        print("ALL THREE PINNED MODEL FILES VERIFIED; no inference or service changes")
        return 0
    except Exception:
        logger.exception("Model installation failed")
        return 1


if __name__=="__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
