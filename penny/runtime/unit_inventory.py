"""Bounded read-only inventory of Penny units in both systemd managers."""
import logging
import re
import subprocess

logger = logging.getLogger(__name__)
LANES = ("inference", "bridge", "activity", "learning", "discovery")
NAME = re.compile(r"penny[-a-zA-Z0-9_.@]+\.(service|timer)")
LIVE = {"active", "activating", "deactivating", "reloading", "refreshing"}
ACTIVE_STATES = LIVE | {"inactive", "failed", "maintenance"}
ENABLED = {"enabled", "enabled-runtime"}
QUIET = {"disabled", "static", "masked", "masked-runtime"}
FILE_STATES = ENABLED | QUIET | {"indirect", "linked", "linked-runtime",
                               "generated", "transient", "alias", "bad"}


def collect(scope, command):
    if scope not in ("user", "system") or command not in ("list-units", "list-unit-files"):
        raise ValueError("invalid inventory request")
    argv = ["systemctl", "--" + scope, command, "--no-pager", "--no-legend",
            "--plain", "--type=service,timer"]
    if command == "list-units":
        argv.append("--all")
    # Passed literally, not expanded by a shell.
    argv.append("penny*")
    result = subprocess.run(argv, capture_output=True, text=True, timeout=5,
                            check=False)
    if result.returncode or len(result.stdout) > 65536:
        raise RuntimeError("service inventory unavailable")
    rows = {}
    for line in result.stdout.splitlines():
        parts = line.split()
        if not parts:
            continue
        if not NAME.fullmatch(parts[0]) or parts[0] in rows:
            raise ValueError("unrecognized unit listing")
        if command == "list-units":
            if len(parts) < 4 or parts[2] not in ACTIVE_STATES:
                raise ValueError("unrecognized active state")
            rows[parts[0]] = parts[2]
        else:
            if len(parts) < 2 or parts[1] not in FILE_STATES:
                raise ValueError("unrecognized unit file state")
            rows[parts[0]] = parts[1]
    return rows


def classify(managers):
    """Count deployment instances, not each service/timer as another worker."""
    if set(managers) != {"user", "system"}:
        raise ValueError("both service managers required")
    if any(m["status"] != "collected" for m in managers.values()):
        return {"status": "unavailable", "overlaps": [], "review_units": []}
    overlaps = []
    review = []
    known = {f"penny-{prefix}{lane}.{suffix}"
             for prefix in ("", "isolated-") for lane in LANES
             for suffix in ("service", "timer")}
    for lane in LANES:
        instances = []
        for scope, manager in managers.items():
            for prefix in ("", "isolated-"):
                names = [f"penny-{prefix}{lane}.{suffix}"
                         for suffix in ("service", "timer")]
                if any(manager["active"].get(n) in LIVE or
                       manager["files"].get(n) in ENABLED for n in names):
                    instances.append(scope + ":" + ("isolated" if prefix else "legacy"))
        if len(instances) > 1:
            overlaps.append({"lane": lane, "instances": instances})
    for scope, manager in managers.items():
        for name in sorted(set(manager["active"]) | set(manager["files"])):
            active = manager["active"].get(name)
            file_state = manager["files"].get(name)
            if (file_state not in (None, *ENABLED, *QUIET)
                    or active in {"failed", "maintenance"}
                    or (name not in known and
                        (active in LIVE or file_state in ENABLED))):
                review.append(scope + ":" + name)
    return {"status": ("overlap_detected" if overlaps else
                       "review_required" if review else "no_known_overlap"),
            "overlaps": overlaps, "review_units": review}


def inventory():
    managers = {}
    for scope in ("user", "system"):
        try:
            managers[scope] = {"status": "collected",
                               "active": collect(scope, "list-units"),
                               "files": collect(scope, "list-unit-files")}
        except Exception as exc:
            logger.warning("Penny %s unit inventory unavailable (%s)", scope,
                           type(exc).__name__)
            managers[scope] = {"status": "unavailable", "active": {}, "files": {}}
    return {"managers": managers, **classify(managers)}
