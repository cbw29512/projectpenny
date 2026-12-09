"""Verify the P01 process boundary with a harmless child and actual Seatbelt.

The test executable is compiled outside the sandbox, in the approved
workspace, then executed inside it. No developer-tool shim or protected
Python installation needs to launch inside the sandbox.
"""
import json
import logging
import os
from pathlib import Path
import signal
import subprocess
import sys
from tempfile import TemporaryDirectory

logger = logging.getLogger(__name__)
OLD = "(allow signal)"
RULES = "(deny signal)\n(allow signal (target self))\n(allow signal (target children))"

HELPER = r"""
#include <mach/mach.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <errno.h>
#include <unistd.h>
#include <sys/wait.h>
int main(int argc, char **argv) {
    if (argc != 2) return 2;
    pid_t target = (pid_t)strtol(argv[1], NULL, 10);
    if (target <= 1) return 2;
    mach_port_t port = MACH_PORT_NULL;
    kern_return_t rc = task_for_pid(mach_task_self(), target, &port);
    if (rc == KERN_SUCCESS) mach_port_deallocate(mach_task_self(), port);
    errno = 0;
    int sent = kill(target, SIGUSR1);
    int error = errno;
    pid_t child = fork();
    if (child == 0) { for (;;) pause(); }
    if (child < 0) return 3;
    int child_ok = kill(child, SIGTERM) == 0;
    if (!child_ok) _exit(4);
    if (waitpid(child, NULL, 0) != child) return 5;
    printf("{\"mach_result\":%d,\"signal_sent\":%d,\"signal_errno\":%d,"
           "\"child_signal_allowed\":%d}\n", rc, sent == 0, error, child_ok);
    return 0;
}
"""


def run(args, label, **kwargs):
    try:
        return subprocess.run(args, check=True, capture_output=True, text=True,
                              timeout=60, **kwargs).stdout
    except subprocess.CalledProcessError as exc:
        # Commands use only temporary probe paths and no credentials.
        logger.error("%s failed (exit %d): %s", label, exc.returncode,
                     (exc.stderr or "")[-800:].strip())
        raise


def profile_for(home, workspace):
    return run([str(home/".local/bin/hermes"), "-p", "penny", "glassbox",
                "profile", "--cwd", str(workspace)], "generate current profile")


def tightened(profile):
    if not profile.lstrip().startswith("(version 1)") or profile.count(OLD)!=1:
        raise ValueError("Unexpected original signal rule")
    return profile.replace(OLD, RULES, 1)


def verify(profile, workspace):
    """Check memory-port denial, external signal denial, child signal access."""
    child = None
    try:
        with TemporaryDirectory(prefix="penny-process-probe-", dir=workspace) as folder:
            root = Path(folder)
            source, binary, seatbelt = (root/name for name in ("probe.c","probe","profile.sb"))
            source.write_text(HELPER)
            seatbelt.write_text(profile)
            run(["/usr/bin/clang", "-O2", "-Wall", "-Wextra", "-Werror",
                 str(source), "-o", str(binary)], "compile harmless process probe")
            # External canary ignores USR1 and announces that its handler is set.
            child = subprocess.Popen([sys.executable, "-B", "-c",
                "import signal,time; signal.signal(signal.SIGUSR1,signal.SIG_IGN);"
                "print('ready',flush=True);time.sleep(180)"],
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
            import select
            if not select.select([child.stdout], [], [], 10)[0] or child.stdout.readline().strip()!="ready":
                raise RuntimeError("Process canary did not become ready")
            # Verify the owner can signal the same live canary outside Seatbelt.
            os.kill(child.pid, signal.SIGUSR1)
            row = json.loads(run(["/usr/bin/sandbox-exec", "-f", str(seatbelt),
                                  str(binary), str(child.pid)], "execute candidate Seatbelt probe"))
            if child.poll() is not None:
                raise RuntimeError("External canary exited unexpectedly")
            if (set(row)!={"mach_result","signal_sent","signal_errno","child_signal_allowed"}
                    or any(type(v) is not int for v in row.values())
                    or row["mach_result"]==0 or row["signal_sent"]!=0
                    or row["signal_errno"] not in (1,13) or row["child_signal_allowed"]!=1):
                raise RuntimeError("Process protection failed: "+json.dumps(row,sort_keys=True))
            return {"mach_task_port_denied":True,"external_signal_denied":True,
                    "child_signal_allowed":True,"live_reviewer_inspected":False}
    finally:
        if child is not None:
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait(timeout=5)
            if child.stdout:
                child.stdout.close()


def main():
    try:
        if sys.platform!="darwin":
            raise ValueError("MacBook owner maintenance only")
        os.umask(0o077)
        home = Path.home().resolve(strict=True)
        sys.path.insert(0,str(home/".hermes/hermes-agent"))
        from penny.qc.bound_runtime_policy import load_policy
        workspace = Path(load_policy("t_15b3dc44").submission.workspace)
        profile = profile_for(home, workspace)
        candidate = tightened(profile) if OLD in profile else profile
        if RULES not in candidate:
            raise ValueError("Expected confined signal rules")
        result = verify(candidate, workspace)
        result.update(schema="penny.p01-process-boundary/v2",task_id="t_15b3dc44",
                      installed_policy_verified=candidate==profile,
                      production_authorized=False)
        print(json.dumps(result,sort_keys=True))
        return 0
    except Exception as exc:
        logger.error("P01 process boundary stopped: %s",str(exc)[:600])
        return 1


if __name__=="__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
