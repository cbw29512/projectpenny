"""Exercise the supervisor with isolated paths and no production commands."""

import fcntl
import hashlib
import json
import os
from pathlib import Path
import shlex
import socket
import subprocess
import tempfile
import unittest


SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
HELD = {"task_id": "t_15b3dc44", "status": "blocked", "assignee": "penny",
        "current_run_id": None}

STUBS = r"""
id() { printf '0\n'; }
stat() {
    if [[ "$2" == %u ]]; then
        test -e "$3" || return 1
        printf '0\n'
    else
        command stat "$@"
    fi
}
getent() { echo 'spare:x:0:0::/home/spare:/bin/bash'; }
sleep() { command sleep 0.02; }
systemctl() {
    [[ "$2" == penny-qc-proxy.service || "$1" == is-active ]] || return 90
    case "$1:${4:-}" in
        show:ActiveState)
            if [[ -e "$FIXTURE/active" ]]; then echo active; else echo inactive; fi ;;
        show:UnitFileState) echo disabled ;;
        show:DropInPaths) ;;
        start:) echo qc-start >>"$FIXTURE/trace"; touch "$FIXTURE/active" ;;
        stop:) echo qc-stop >>"$FIXTURE/trace"; rm "$FIXTURE/active" ;;
        is-active:) test -e "$FIXTURE/active" ;;
        *) return 91 ;;
    esac
}
runuser() {
    [[ "$1 $2 $3 $4" == '-u spare -- env' ]] || return 92
    shift 7
    case "$1" in
        /bin/bash)
            echo guard-start >>"$FIXTURE/trace"
            echo P01_GUARD_READY
            local deadline=$((SECONDS+5))
            until [[ -e "${!#}/stop" ]]; do
                (( SECONDS < deadline )) || return 98
                sleep 1
            done
            echo guard-stop >>"$FIXTURE/trace" ;;
        /usr/bin/ssh)
            [[ " $* " == *' StrictHostKeyChecking=yes '* &&
               " $* " == *' BatchMode=yes '* &&
               " $* " == *' IdentitiesOnly=yes '* ]] || return 93
            local operation="${!#}"
            operation="${operation##* }"
            echo "$operation" >>"$FIXTURE/trace"
            case "$operation" in
                status)
                    if [[ -e "$FIXTURE/released" ]]; then
                        cat "$FIXTURE/terminal.json"
                    else
                        cat "$FIXTURE/live.json"
                    fi ;;
                release|recover-run18|recover-run19)
                    test -e "$ATTEMPT/release-attempted" || return 94
                    test -e "$FIXTURE/active" || return 95
                    test "$REFUSE" != yes || return 1
                    touch "$FIXTURE/released"
                    echo '{}' ;;
                *) return 96 ;;
            esac ;;
        *) return 97 ;;
    esac
}
"""


class DetachedSupervisorTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.state = self.root / "state"
        self.prior = self.state / "recovery-18"
        self.prior.mkdir(parents=True)
        self.attempt = self.state / "recovery-19"
        for directory in (self.state, self.prior):
            (directory / "release-attempted").write_text("historical attempt\n")
            self.write_json(directory / "status.json", HELD)
        (self.prior / "release.json").write_text("historical release\n")
        self.write_json(self.root / "live.json", HELD)
        self.write_json(self.root / "terminal.json", HELD | {
            "status": "done", "verified_pass": True, "receipt_sha256": "a" * 64,
        })
        (self.root / "trace").touch()
        (self.root / "stubs").write_text(STUBS)
        (self.root / "activation").write_text("offline approval\n")
        (self.root / "unit").touch()
        (self.root / "approved-unit").touch()
        (self.root / "0").mkdir()
        bus = self.enterContext(socket.socket(socket.AF_UNIX))
        bus.bind(str(self.root / "0" / "bus"))

        # Redirect deployment paths in the fixture. Production has no test switches.
        script = (SCRIPTS / "run_p01_detached.sh").read_text()
        approval = hashlib.sha256((self.root / "activation").read_bytes()).hexdigest()
        script = "\n".join(
            f"APPROVAL={approval}" if line.startswith("APPROVAL=") else line
            for line in script.split("\n")
        )
        for original, substitute in {
            "/etc/penny-qc/activation.json": self.root / "activation",
            '/etc/systemd/system/"$QC"': self.root / "unit",
            "/opt/penny/qc/units/production.service": self.root / "approved-unit",
            "/run/user": self.root,
            "/var/lib/penny-p01-pilot": self.state,
            "/run/penny-p01-control.XXXXXXXX": self.root / "control.XXXXXXXX",
        }.items():
            script = script.replace(original, shlex.quote(str(substitute)))
        self.script = self.root / "run_p01_detached.sh"
        self.script.write_text(script)
        for name in ("p01_owner_release.py", "p01_supervised_resource_window.sh"):
            (self.root / name).touch()

    @staticmethod
    def write_json(path, value):
        path.write_text(json.dumps(value))

    def supervise(self, mode="recover-run19", *, refuse=False):
        return subprocess.run(
            ["bash", str(self.script), "spare", mode],
            env=os.environ | {
                "BASH_ENV": str(self.root / "stubs"),
                "FIXTURE": str(self.root), "ATTEMPT": str(self.attempt),
                "REFUSE": "yes" if refuse else "no",
            },
            text=True, capture_output=True, timeout=10,
        )

    def trace(self):
        return (self.root / "trace").read_text().splitlines()

    def test_run19_uses_separate_evidence_and_existing_qc_lifecycle(self):
        historical = {p: p.read_bytes() for d in (self.state, self.prior)
                      for p in d.iterdir() if p.is_file()}
        result = self.supervise()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.trace(), [
            "status", "guard-start", "qc-start", "recover-run19",
            "status", "qc-stop", "guard-stop",
        ])
        self.assertTrue((self.attempt / "verified-pass.json").is_file())
        for path, content in historical.items():
            self.assertEqual(path.read_bytes(), content)

    def test_missing_prior_attempt_stops_before_resource_window(self):
        (self.prior / "release-attempted").unlink()
        self.assertNotEqual(self.supervise().returncode, 0)
        self.assertEqual(self.trace(), [])
        self.assertFalse(self.attempt.exists())

    def test_prior_verified_pass_stops_before_resource_window(self):
        (self.prior / "verified-pass.json").touch()
        self.assertNotEqual(self.supervise().returncode, 0)
        self.assertEqual(self.trace(), [])

    def test_prior_state_must_be_blocked_without_a_current_run(self):
        self.write_json(self.prior / "status.json", HELD | {"current_run_id": 19})
        self.assertNotEqual(self.supervise().returncode, 0)
        self.assertEqual(self.trace(), [])

    def test_shared_lock_excludes_recovery(self):
        with (self.state / "lock").open("w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.assertNotEqual(self.supervise().returncode, 0)
        self.assertEqual(self.trace(), [])
        self.assertFalse(self.attempt.exists())

    def test_live_card_must_still_be_held_before_acquiring_resources(self):
        self.write_json(self.root / "live.json", HELD | {"status": "ready"})
        self.assertNotEqual(self.supervise().returncode, 0)
        self.assertEqual(self.trace(), ["status"])
        self.assertFalse((self.attempt / "release-attempted").exists())

    def test_failed_handler_is_cleaned_up_and_never_replayed(self):
        self.assertNotEqual(self.supervise(refuse=True).returncode, 0)
        self.assertEqual(self.trace(), [
            "status", "guard-start", "qc-start", "recover-run19", "qc-stop", "guard-stop",
        ])
        self.assertTrue((self.attempt / "release-attempted").is_file())
        self.assertFalse((self.attempt / "verified-pass.json").exists())
        trace = self.trace()
        self.assertNotEqual(self.supervise().returncode, 0)
        self.assertEqual(self.trace(), trace)

    def test_done_without_independent_qc_is_not_accepted(self):
        self.write_json(self.root / "terminal.json", HELD | {
            "status": "done", "verified_pass": False, "receipt_sha256": "a" * 64,
        })
        self.assertNotEqual(self.supervise().returncode, 0)
        self.assertFalse((self.attempt / "verified-pass.json").exists())
        self.assertEqual(self.trace()[-2:], ["qc-stop", "guard-stop"])

    def test_legacy_recovery_still_dispatches_run18(self):
        self.prior.rename(self.root / "saved-prior")
        self.attempt = self.prior
        result = self.supervise("recover-run18")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("recover-run18", self.trace())
        self.assertTrue((self.prior / "verified-pass.json").is_file())
