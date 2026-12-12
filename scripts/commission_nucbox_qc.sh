#!/usr/bin/env bash
# Commission only the existing, already authorized dedicated QC unit.
# Run during an owner-approved idle maintenance window, not during Research.
set -Eeuo pipefail
umask 077
trap 'echo "ERROR: QC commissioning stopped at line $LINENO" >&2' ERR
test "$(uname -s)" = Linux
test "$(id -u)" = 0
# A supervised P01 window uses the same activation and live checks, but
# must not leave QC configured to start on reboot before shared admission.
mode=persistent
if [ "$#" = 1 ] && [ "$1" = --supervised ]; then
    mode=supervised
    shift
fi
test "$#" = 0
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
APP=/opt/penny/qc
ETC=/etc/penny-qc
NAME=penny-qc-proxy.service
UNIT=/etc/systemd/system/$NAME
test ! -L "$ETC/.provision.lock"
exec 9>"$ETC/.provision.lock"
flock -n 9
cmp -s "$UNIT" "$APP/units/production.service"
cmp -s "$UNIT" "$ROOT/deployment/qc/penny-qc-proxy-production.service"
for file in "$UNIT" "$ETC/activation.json" "$ETC/semantic-report.jsonl" "$ETC/token"; do
    test -f "$file" && test ! -L "$file"
    test "$(stat -c %u "$file")" = 0
    test "$(stat -c %h "$file")" = 1
done
for name in activation.json semantic-report.jsonl token; do
    test "$(stat -c %a "$ETC/$name")" = 600
done
systemctl daemon-reload
test "$(systemctl show "$NAME" -p FragmentPath --value)" = "$UNIT"
test -z "$(systemctl show "$NAME" -p DropInPaths --value)"
test "$(systemctl show "$NAME" -p ActiveState --value)" = inactive
test "$(systemctl show "$NAME" -p UnitFileState --value)" = disabled
listeners="$(ss -H -ltn 'sport = :18883')"
test -z "$listeners"
# Exact candidate code and resident model are mandatory; no model pull/load.
"$APP/venv/bin/python" -I -B - "$APP/app" "$ROOT/penny/qc" <<'PY'
import logging
from pathlib import Path
import sys
try:
    sys.path.insert(0, sys.argv[1])
    from penny.qc.activation_gate import MODULES
    from penny.qc.proxy_main import load_settings
    from penny.qc.ollama_transport import local_request
    installed = Path(sys.argv[1]) / "penny/qc"
    for module in MODULES:
        name = module + ".py"
        if (installed / name).read_bytes() != (Path(sys.argv[2]) / name).read_bytes():
            raise ValueError("Installed runtime differs from reviewed checkout")
    _, protocol, _ = load_settings("/etc/penny-qc/proxy.json",
                                    "/etc/penny-qc/token", inspection_enabled=False)
    cfg = protocol.state.adapter.config
    rows = local_request("/api/ps", timeout=5, max_response_bytes=65536)["models"]
    if (len(rows) != 1 or rows[0]["name"] != cfg.model
            or rows[0]["digest"] != cfg.model_digest
            or rows[0]["context_length"] != cfg.context):
        raise ValueError("Expected sole resident qualified model")
except Exception as exc:
    logging.error("Production preflight refused (%s)", type(exc).__name__)
    raise SystemExit(1)
PY
passed=0
cleanup() {
    rc=$?
    trap - EXIT
    if [ "$passed" = 0 ]; then
        if ! systemctl disable --now "$NAME"; then
            echo "ERROR: inspect dedicated QC unit manually; stop and disable required" >&2
            exit 1
        fi
        echo "QC commissioning failed; unit stopped and disabled" >&2
    fi
    exit "$rc"
}
trap cleanup EXIT
systemctl start "$NAME"
"$APP/venv/bin/python" -B "$ROOT/scripts/qualify_production_qc_http.py"
pid="$(systemctl show "$NAME" -p MainPID --value)"
[[ "$pid" =~ ^[1-9][0-9]*$ ]]
# Test automatic recovery without modifying any other service.
systemctl kill --kill-whom=main --signal=SIGKILL "$NAME"
recovered=0
for ((i=0;i<40;i++)); do
    newpid="$(systemctl show "$NAME" -p MainPID --value)"
    if [[ "$newpid" =~ ^[1-9][0-9]*$ ]] && [ "$newpid" != "$pid" ] &&
        systemctl is-active --quiet "$NAME"; then
        recovered=1
        break
    fi
    sleep 1
done
test "$recovered" = 1
"$APP/venv/bin/python" -B "$ROOT/scripts/qualify_production_qc_http.py"
# Boot enablement is last, after two real checks and automatic recovery.
# The supervised caller owns cleanup of this active, disabled service.
if [ "$mode" = persistent ]; then
    systemctl enable "$NAME"
    test "$(systemctl show "$NAME" -p UnitFileState --value)" = enabled
    systemctl is-active --quiet "$NAME"
    passed=1
    echo "QC ACTIVE AND ENABLED — reboot and cross-host native cycle still unverified."
else
    test "$(systemctl show "$NAME" -p UnitFileState --value)" = disabled
    systemctl is-active --quiet "$NAME"
    passed=1
    echo "QC ACTIVE, BOOT DISABLED — supervised caller must stop QC on exit."
fi
