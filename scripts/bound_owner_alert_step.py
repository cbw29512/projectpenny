"""Run the existing restricted owner-alert installer within held maintenance."""
import logging
from pathlib import Path
import re
import subprocess
import sys

logger = logging.getLogger(__name__)


def make_step(repo, backup, recipient, task, *, run=subprocess.run):
    """Preflight before stop; apply only during the existing stopped window."""
    try:
        if not re.fullmatch(r"[^@\s<>]+@[^@\s<>]+\.[^@\s<>]+", recipient):
            raise ValueError("Explicit existing owner email required")
        if (not re.fullmatch(r"t_[a-f0-9]{8}", task)
                or task in ("t_7ebe22d4", "t_c25152fe")):
            raise ValueError("Explicit approved production task required")
        script = Path(repo) / "scripts/install_owner_alert_route.py"
        if script.resolve(strict=True) != script or not script.is_file():
            raise ValueError("Unexpected owner alert installer")
        # -I excludes user packages; add only the exact checkout scripts for
        # the installer's existing sibling imports. No recipient in log text.
        command = [sys.executable, "-I", "-B", "-c",
                   "import runpy,sys; from pathlib import Path; "
                   "p=sys.argv.pop(1); sys.path.insert(0,str(Path(p).parent)); "
                   "runpy.run_path(p,run_name='__main__')",
                   str(script), "--recipient", recipient, "--include-done-task", task]

        def execute(apply):
            try:
                args = command + (["--apply", "--backup", str(backup/"owner-alert")] if apply else [])
                run(args, stdin=subprocess.DEVNULL, check=True, timeout=90)
            except Exception:
                logger.error("Owner alert %s failed; inspect local maintenance evidence",
                             "apply" if apply else "preflight")
                raise
        return execute
    except Exception:
        logger.exception("Owner alert maintenance step refused")
        raise
