"""Publish local prepared assets only after their complete evidence validates."""
from contextlib import contextmanager
import logging
from pathlib import Path
from tempfile import mkdtemp

logger=logging.getLogger(__name__)


@contextmanager
def staged_directory(destination):
    """A failed preparation remains diagnostic evidence, not a usable checkpoint.

    Stage on the same filesystem as the destination, then publish via rename.
    The caller must validate all staged inputs before leaving the context.
    """
    try:
        destination=Path(destination)
        if destination.exists() or destination.is_symlink():
            raise FileExistsError("Prepared destination already exists")
        if not destination.parent.is_dir():
            raise ValueError("Prepared destination parent missing")
        stage=Path(mkdtemp(prefix=destination.name+".staging-",dir=destination.parent))
        try:
            yield stage
            if destination.exists() or destination.is_symlink():
                raise FileExistsError("Prepared destination appeared during staging")
            stage.rename(destination)
        except BaseException:
            logger.warning("Uncommitted preparation preserved at %s",stage)
            raise
    except Exception:
        logger.exception("Atomic preparation stopped")
        raise
