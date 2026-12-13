"""Reconstruct exact native source variants without editing the installed runtime."""
import logging
from pathlib import Path
import subprocess

logger = logging.getLogger(__name__)
# Previously target-qualified complete three-patch stack; not arbitrary history.
PRIOR_QUALIFIED = ("24566c57b1ac3382fd6bda56b0e6f9a41a8aad10",
                   "517fa7ddbe47e79b1233c364ea584ef11efc65a7",
                   "c009cd3c3959dc3ab1d93d461f1bf601c025ae50")


def build_variants(repo, live, root, revision, *, pin, targets, patches):
    """Return all prefix variants from one exact pinned upstream archive."""
    try:
        native = root / "native"
        native.mkdir()
        with (root / "native.tar").open("wb") as stream:
            subprocess.run(["git","-C",str(live),"archive",pin,*targets],
                           check=True,stdout=stream)
        subprocess.run(["tar","-xf",str(root/"native.tar"),"-C",str(native)],check=True)
        subprocess.run(["git","init","-q",str(native)],check=True)
        def read(relative):
            path=native/relative
            if path.resolve(strict=True)!=path or not path.is_file():
                raise ValueError("Unsafe reconstructed native path: "+relative)
            return path.read_bytes()
        variants={p:[read(p)] for p in targets}
        for patch in patches:
            path=root/(patch+".patch")
            name=f"patches/hermes-a6d60eda-{patch}.patch"
            path.write_bytes(subprocess.check_output(["git","-C",str(repo),"show",revision+":"+name]))
            command=["git","-C",str(native),"apply",*[f"--include={p}" for p in targets]]
            subprocess.run([*command,"--check",str(path)],check=True)
            subprocess.run([*command,str(path)],check=True)
            subprocess.run([*command,"--reverse","--check",str(path)],check=True)
            for p in targets:
                variants[p].append(read(p))
        return variants
    except Exception:
        logger.exception("Exact native source reconstruction stopped")
        raise


def extend_prior_variants(repo,live,root,revision,variants,*,pin,targets,patches):
    """Only allow full bytes from previously qualified ancestor patch stacks."""
    try:
        for index,prior in enumerate(PRIOR_QUALIFIED):
            subprocess.run(["git","-C",str(repo),"merge-base","--is-ancestor",prior,revision],
                           check=True)
            folder=root/("qualified-ancestor-"+str(index))
            folder.mkdir()
            old=build_variants(repo,live,folder,prior,pin=pin,targets=targets,patches=patches)
            for p in targets:
                # Only the complete earlier stack is an additional allowed variant.
                variants[p].append(old[p][-1])
        return variants
    except Exception:
        logger.exception("Prior native qualification reconciliation stopped")
        raise
