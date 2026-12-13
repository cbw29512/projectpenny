"""Explicit, pinned Base Klein precision candidates; never silently downgrade."""
from pathlib import Path
import logging

logger=logging.getLogger(__name__)
MODELS={
    "q8":("mflux-community/flux-2-klein-base-4b-mflux-q8",
          "eba2ef41e5ac332b91f845f297086b23925e683d"),
    "q6":("mflux-community/flux-2-klein-base-4b-mflux-q6",
          "838b7c13c3a54fcabb22602150976300db0b033e"),
}


def pinned_snapshot(model_path, precision):
    try:
        if precision not in MODELS:
            raise ValueError("Unsupported explicit precision")
        name,revision=MODELS[precision]
        path=Path(model_path).resolve(strict=True)
        if (not path.is_dir() or path.name!=revision
                or path.parent.name!="snapshots"
                or path.parent.parent.name!="models--"+name.replace("/","--")):
            raise ValueError("Require exact selected model snapshot")
        return path,name,revision
    except Exception:
        logger.exception("Pinned MLX model selection refused")
        raise
