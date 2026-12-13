"""Resolve the existing observer, never search for or start a new service."""
import logging
import os
from pathlib import Path
import plistlib
import re

logger = logging.getLogger(__name__)
LABEL = "com.penny.animation-observer"
PLIST = Path("/Library/LaunchDaemons") / (LABEL + ".plist")


def resolve_observer(plist, home, user):
    """Only support an explicit Python collector launch owned by the operator."""
    try:
        home = Path(home).resolve(strict=True)
        if plist.get("Label") != LABEL or plist.get("UserName") != user:
            raise ValueError("Unexpected observer identity")
        args = plist.get("ProgramArguments")
        if (type(args) is not list or len(args) < 2
                or any(type(arg) is not str for arg in args)):
            raise ValueError("Unexpected observer arguments")
        if plist.get("Program", args[0]) != args[0]:
            raise ValueError("Unexpected observer executable")
        interpreter = Path(args[0])
        if (not interpreter.is_absolute() or not interpreter.is_file()
                or not os.access(interpreter, os.X_OK)
                or not re.fullmatch(r"python(?:3(?:\.[0-9]+)?)?", interpreter.name)):
            raise ValueError("Expected existing Python interpreter")
        # Do not interpret a wrapper, shell, -c or -m command as a file path.
        script_args = args[1:]
        while script_args and script_args[0] in ("-B", "-u", "-I", "-E", "-s"):
            script_args = script_args[1:]
        if len(script_args) != 1:
            raise ValueError("Observer is not an exact direct collector launch")
        collector = Path(script_args[0])
        if (not collector.is_absolute() or collector.resolve(strict=True) != collector
                or not collector.is_relative_to(home)
                or collector.name != "collector.py" or collector.parent.name != "studio"):
            raise ValueError("Unexpected collector location")
        if not collector.is_file() or collector.stat().st_uid != os.getuid():
            raise ValueError("Unexpected collector ownership")
        return interpreter, collector.parent.parent
    except Exception as exc:
        logger.warning("Observer identity refused (%s)", type(exc).__name__)
        raise


def read_identity(home, user):
    # The manager-owned plist must not be replaceable by the observer user.
    if PLIST.is_symlink() or PLIST.stat().st_uid != 0 or PLIST.stat().st_mode & 0o022:
        raise ValueError("Unexpected LaunchDaemon ownership")
    with PLIST.open("rb") as stream:
        raw = stream.read(65537)
    if len(raw) > 65536:
        raise ValueError("Observer plist exceeds byte limit")
    return resolve_observer(plistlib.loads(raw), home, user)


def running_pid(status):
    """Parse only the top-level launchctl process state and PID."""
    if not re.search(r"(?m)^\tstate = running\s*$", status):
        raise ValueError("Observer not running")
    pids = re.findall(r"(?m)^\tpid = ([1-9][0-9]*)\s*$", status)
    if len(pids) != 1:
        raise ValueError("Observer process identity unavailable")
    return int(pids[0])
