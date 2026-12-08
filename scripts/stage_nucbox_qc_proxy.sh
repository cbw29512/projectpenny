#!/usr/bin/env bash
# Stage the existing proxy on NucBox; never start it or commission a model.
# Run only from an owner-reviewed exact checkout. Inputs stay outside Git.
set -Eeuo pipefail
umask 077
trap 'echo "ERROR: QC staging failed at line $LINENO" >&2' ERR
test "$(uname -s)" = Linux
test "$(id -u)" = 0
test "$#" = 2 || { echo "Usage: sudo bash $0 /absolute/proxy.json /absolute/token" >&2; exit 2; }
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
CONFIG="$1"
TOKEN="$2"
APP=/opt/penny/qc
ETC=/etc/penny-qc
UNIT=/etc/systemd/system/penny-qc-proxy.service
created_app=0
created_etc=0
created_unit=0
created_parent=0
passed=0
cleanup() {
    rc=$?
    set +e
    if [ "$passed" = 0 ]; then
        # These paths were absent before this invocation; never remove existing services.
        if [ "$created_unit" = 1 ]; then rm -f -- "$UNIT"; fi
        if [ "$created_etc" = 1 ]; then rm -rf -- "$ETC"; fi
        if [ "$created_app" = 1 ]; then rm -rf -- "$APP"; fi
        if [ "$created_parent" = 1 ]; then rmdir -- /opt/penny; fi
    fi
    exit "$rc"
}
trap cleanup EXIT
for input in "$CONFIG" "$TOKEN"; do
    [[ "$input" = /* && -f "$input" && ! -L "$input" ]]
    test "$(stat -c %h -- "$input")" = 1
    # Explicit private source files; never accept group/world access.
    test "$(stat -c %a -- "$input")" = 600
done
test "$CONFIG" != "$TOKEN"
# Refuse replacement, including dangling symlinks and an already loaded unit.
for path in "$APP" "$ETC" "$UNIT"; do
    if [ -e "$path" ] || [ -L "$path" ]; then
        echo "Existing QC deployment object; reconcile before staging" >&2
        exit 1
    fi
done
test "$(systemctl show penny-qc-proxy.service -p LoadState --value)" = not-found
listeners="$(ss -H -ltn 'sport = :18883')"
test -z "$listeners"
if [ ! -e /opt/penny ] && [ ! -L /opt/penny ]; then
    mkdir -m 0755 /opt/penny
    created_parent=1
fi
# Existing parent directories must permit a different service UID to traverse.
# Do not silently chmod an existing shared parent.
source "$ROOT/scripts/qc_directory_access.sh"
qc_traversable / /opt /opt/penny /etc /etc/systemd /etc/systemd/system
mkdir -m 0755 "$APP"
created_app=1
mkdir -m 0755 "$ETC"
created_etc=1
install -d -m 0755 "$APP/app/penny/qc"
# Copy only the existing proxy's runtime modules; no Hermes, kiosk or model changes.
for module in __init__ adapter_config common heartbeat request result ollama_transport proxy_http proxy_main proxy_protocol proxy_state semantic_adapter semantic_response activation_gate semantic_report semantic_exam semantic_exam_suites semantic_exam_cases exam_fixtures exam_runner exam_score review_error_metrics activation_bundle; do
    source="$ROOT/penny/qc/$module.py"
    test -f "$source" && test ! -L "$source"
    install -m 0644 "$source" "$APP/app/penny/qc/$module.py"
done
# Standard-library-only environment. A missing venv capability is a hard stop,
# not permission to install packages or modify the system interpreter.
/usr/bin/python3 -m venv --without-pip "$APP/venv"
# DynamicUser needs traversal/read access to the isolated interpreter.
chmod -R a+rX "$APP/venv"
# Config contains no token; only root may edit it. Token is loaded by systemd.
install -m 0600 "$CONFIG" "$ETC/proxy.json"
install -m 0600 "$TOKEN" "$ETC/token"
"$APP/venv/bin/python" -I -B - "$APP/app" "$ETC/proxy.json" "$ETC/token" <<'PY'
import logging
import sys
try:
    sys.path.insert(0, sys.argv[1])
    from penny.qc.proxy_main import load_settings
    port, _, _ = load_settings(sys.argv[2], sys.argv[3])
    if port != 18883:
        raise ValueError("Dedicated SSH policy requires port 18883")
except Exception as exc:
    logging.error("QC configuration refused (%s)", type(exc).__name__)
    raise SystemExit(1)
PY
# Only the validated non-secret schema is made readable to DynamicUser.
chmod 0644 "$ETC/proxy.json"
source="$ROOT/deployment/qc/penny-qc-proxy.service"
test -f "$source" && test ! -L "$source"
install -m 0644 "$source" "$UNIT"
created_unit=1
# Preserve exact owner-reviewed templates for provisioning and rollback.
install -d -m 0755 "$APP/units"
install -m 0644 "$source" "$APP/units/held.service"
source="$ROOT/deployment/qc/penny-qc-proxy-production.service"
test -f "$source" && test ! -L "$source"
install -m 0644 "$source" "$APP/units/production.service"
systemd-analyze verify "$UNIT"
# A root-only parser and systemd-analyze do not prove service-UID traversal.
qc_traversable "$APP" "$APP/app" "$APP/app/penny" "$APP/app/penny/qc" \
    "$APP/venv" "$APP/venv/bin" "$ETC"
# No daemon-reload, enable, start, Ollama calls or approval in this staging step.
passed=1
echo "QC PROXY STAGED — disabled and uncommissioned; model and target gates remain."
