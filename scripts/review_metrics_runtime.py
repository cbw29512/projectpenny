"""Bind review reporting to the exact installed native runtime, not old checkouts."""
import logging
from pathlib import Path
import subprocess
import sys

logger=logging.getLogger(__name__)
HERMES_REVISION="a6d60eda2aa6d0bf59189a79647ca8e35600a141"


def bind(root, *, home=None, revision=None):
    try:
        home=Path.home() if home is None else Path(home)
        expected=home.resolve(strict=True)/".hermes/hermes-agent"
        root=Path(root)
        if root!=expected or root.resolve(strict=True)!=expected or not root.is_dir():
            raise ValueError("Review metrics require the installed Hermes root")
        actual=(revision(root) if revision is not None else subprocess.check_output(
            ["git","-C",str(root),"rev-parse","HEAD"],text=True,timeout=5).strip())
        if actual!=HERMES_REVISION:
            raise ValueError("Native source revision differs from qualified base")
        if any(name=="penny" or name.startswith(("penny.","hermes_cli.")) or name=="hermes_cli"
               for name in sys.modules):
            raise ValueError("Native modules already imported before runtime binding")
        sys.path.insert(0,str(root))
        return root
    except Exception:
        logger.exception("Installed review runtime binding refused")
        raise


def verify_modules(root, modules):
    try:
        for module in modules:
            expected=root/(module.__name__.replace(".","/")+".py")
            if Path(module.__file__).resolve(strict=True)!=expected:
                raise ValueError("Review reporting imported a non-installed module")
    except Exception:
        logger.exception("Installed review runtime provenance refused")
        raise
