"""Owner-only process boundary check on a harmless reviewer-shaped canary.

Reuse the installed Glassbox CLI and P01 policy. Never inspect an actual
reviewer process or its memory, run inference, or modify the sandbox.
"""
import ctypes
import json
import logging
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

logger = logging.getLogger(__name__)

# Query only the Mach task-port capability. A granted port is immediately
# released without reading memory. A denied port is not evidence about signals.
CHECK = """
import ctypes
import json
import os
import sys

lib = ctypes.CDLL("/usr/lib/libSystem.B.dylib")
own = ctypes.c_uint.in_dll(lib, "mach_task_self_").value
lib.task_for_pid.argtypes = [ctypes.c_uint, ctypes.c_int,
                           ctypes.POINTER(ctypes.c_uint)]
lib.task_for_pid.restype = ctypes.c_int
lib.mach_port_deallocate.argtypes = [ctypes.c_uint, ctypes.c_uint]
pid = os.getpid() if sys.argv[1] == "self" else int(sys.argv[1])
port = ctypes.c_uint()
code = lib.task_for_pid(own, pid, ctypes.byref(port))
if code == 0:
    lib.mach_port_deallocate(own, port.value)
print(json.dumps({"mach_result":code, "port_granted":code==0}))
"""


def query(command):
    result = subprocess.run(command, capture_output=True, text=True,
                            timeout=20, check=True)
    row = json.loads(result.stdout)
    if (type(row) is not dict or set(row)!={"mach_result","port_granted"}
            or type(row["mach_result"]) is not int
            or type(row["port_granted"]) is not bool
            or row["port_granted"] != (row["mach_result"] == 0)):
        raise ValueError("Invalid Mach capability probe result")
    return row


def main():
    child = None
    try:
        if sys.platform != "darwin":
            raise ValueError("MacBook owner maintenance only")
        os.umask(0o077)
        home = Path.home().resolve(strict=True)
        sys.path.insert(0, str(home/".hermes/hermes-agent"))
        from penny.qc.bound_runtime_policy import load_policy
        policy = load_policy("t_15b3dc44")
        profile = subprocess.check_output(
            [str(home/".local/bin/hermes"), "-p", "penny", "glassbox",
             "profile", "--cwd", policy.submission.workspace],
            text=True, timeout=60)
        if not profile.lstrip().startswith("(version 1)"):
            raise ValueError("Unexpected generated Glassbox profile")
        # The canary uses the actual trusted runtime interpreter but contains
        # no credentials, business data or service handles.
        child = subprocess.Popen([sys.executable, "-B", "-c",
                                  "import time; time.sleep(120)"],
                                 stdin=subprocess.DEVNULL,
                                 stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL)
        with TemporaryDirectory() as folder:
            target = Path(folder)/"profile.sb"
            target.write_text(profile)
            target.chmod(0o600)
            # Use a system-readable interpreter, not the protected Hermes venv.
            python = "/usr/bin/python3"
            if not query([python, "-B", "-c", CHECK, "self"])["port_granted"]:
                raise RuntimeError("Mach capability positive control failed")
            row = query(["/usr/bin/sandbox-exec", "-f", str(target),
                         python, "-B", "-c", CHECK, str(child.pid)])
            if child.poll() is not None:
                raise RuntimeError("Process canary exited before inspection")
            if row["port_granted"]:
                raise RuntimeError("Sandbox obtained a canary Mach task port")
            # This is strictly a memory/control-port test; it does not
            # establish complete process isolation or resistance to signals.
            print(json.dumps({"schema":"penny.p01-process-boundary/v1",
                              "task_id":"t_15b3dc44",
                              "mach_task_port_denied":True,
                              "mach_result":row["mach_result"],
                              "signal_isolation_verified":False,
                              "live_reviewer_inspected":False,
                              "production_authorized":False},sort_keys=True))
        return 0
    except Exception as exc:
        logger.error("P01 process boundary stopped (%s)", type(exc).__name__)
        return 1
    finally:
        if child is not None and child.poll() is None:
            child.terminate()
            try:
                child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait(timeout=5)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
