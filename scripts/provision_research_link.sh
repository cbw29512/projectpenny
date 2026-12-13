#!/usr/bin/env bash
# Operator-only qualification setup. Never starts Hermes or releases a task.
set -Eeuo pipefail
umask 077
test "$(uname -s)" = Linux
test "$(id -un)" = spare
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
ACCOUNT=penny-research-link
TARGET=/opt/penny-research-link
STATE=/var/lib/penny-research-link
CONF=/etc/ssh/sshd_config.d/91-penny-research-link.conf
AUTH=/etc/ssh/penny-research-link.authorized_keys
WORK="$(mktemp -d)"
CREATED=()
USER_CREATED=0
RELOAD=0
PASSED=0
cleanup() {
    local rc=$?
    set +e
    if [ "$PASSED" = 0 ]; then
        echo "Setup stopped; rolling back newly created NucBox objects" >&2
        for path in "${CREATED[@]}"; do sudo rm -rf -- "$path"; done
        if [ "$USER_CREATED" = 1 ]; then sudo userdel "$ACCOUNT"; fi
        if [ "$RELOAD" = 1 ]; then
            sudo /usr/sbin/sshd -t && sudo systemctl reload ssh.service ||
                echo "ERROR: Verify restored SSH policy manually" >&2
        fi
    fi
    rm -rf -- "$WORK"
    exit "$rc"
}
trap cleanup EXIT
trap 'echo "ERROR: Research link stopped at line $LINENO" >&2' ERR
sudo -v
systemctl is-active --quiet ssh.service
sudo /usr/sbin/sshd -t
if getent passwd "$ACCOUNT" >/dev/null || getent group "$ACCOUNT" >/dev/null; then
    echo "Existing Research identity; reconcile instead of overwriting" >&2
    exit 1
fi
for path in "$TARGET" "$STATE" "$CONF" "$AUTH"; do
    if sudo test -e "$path" || sudo test -L "$path"; then
        echo "Existing Research object: $path; reconcile instead of overwriting" >&2
        exit 1
    fi
done
test -z "$(find "$ROOT/penny" ! -type f ! -type d -print)"
for name in model.json sources.json run-research penny-research-link.conf; do
    test -f "$ROOT/deployment/research/$name"
    test ! -L "$ROOT/deployment/research/$name"
done
# Verify host identity against the operator-observed preflight pin.
HOST_PUB="$(awk 'NR==1 {print $1,$2}' /etc/ssh/ssh_host_ed25519_key.pub)"
[[ "$HOST_PUB" =~ ^ssh-ed25519\ [A-Za-z0-9+/=]+$ ]]
printf '%s\n' "$HOST_PUB" > "$WORK/host.pub"
test "$(ssh-keygen -lf "$WORK/host.pub" | awk '{print $2}')" = \
    'SHA256:7qR2nqUfpBCutcvV7xLTbxZpDpkLef36X+FQfyfTYOs'
echo "=== CREATE DEDICATED MACBOOK QUALIFICATION KEY ==="
ssh -T -F /dev/null -i "$HOME/.ssh/penny_macbook_ed25519" \
    -o BatchMode=yes -o IdentitiesOnly=yes -o StrictHostKeyChecking=yes \
    -o ClearAllForwardings=yes -o ForwardAgent=no -o ForwardX11=no \
    -o ConnectTimeout=5 -o UpdateHostKeys=no \
    chriswilson@192.168.50.59 "bash -s -- '$HOST_PUB'" > "$WORK/client.pub" <<'MAC'
set -Eeuo pipefail
umask 077
test "$(uname -s)" = Darwin
test "$(id -un)" = chriswilson
D="$HOME/.penny-research-link"
if [ ! -e "$D" ] && [ ! -L "$D" ]; then mkdir -m 700 "$D"; fi
test -d "$D" && test ! -L "$D"
test "$(stat -f '%u:%Lp' "$D")" = "$(id -u):700"
KEY="$D/identity"
KNOWN="$D/known_hosts"
if [ ! -e "$KEY" ] && [ ! -e "$KEY.pub" ] && [ ! -L "$KEY" ] && [ ! -L "$KEY.pub" ]; then
    /usr/bin/ssh-keygen -q -t ed25519 -N '' -C penny-research-link -f "$KEY"
fi
for p in "$KEY" "$KEY.pub"; do test -f "$p" && test ! -L "$p"; done
test "$(stat -f '%u:%Lp' "$KEY")" = "$(id -u):600"
PUB=$(/usr/bin/ssh-keygen -y -P '' -f "$KEY" | awk '{print $1,$2}')
test "$PUB" = "$(awk 'NR==1 {print $1,$2}' "$KEY.pub")"
PIN="192.168.50.50 $1"
if [ ! -e "$KNOWN" ] && [ ! -L "$KNOWN" ]; then
    (set -o noclobber; printf '%s\n' "$PIN" > "$KNOWN")
fi
test -f "$KNOWN" && test ! -L "$KNOWN"
test "$(stat -f '%u:%Lp' "$KNOWN")" = "$(id -u):600"
test "$(cat "$KNOWN")" = "$PIN"
printf '%s\n' "$PUB"
MAC
CLIENT_PUB="$(cat "$WORK/client.pub")"
[[ "$CLIENT_PUB" =~ ^ssh-ed25519\ [A-Za-z0-9+/=]+$ ]]
ssh-keygen -lf "$WORK/client.pub"
printf 'from="192.168.50.59",restrict %s penny-research-link\n' "$CLIENT_PUB" > "$WORK/authorized_keys"
echo "=== INSTALL ONLY NEW RESEARCH QUALIFICATION OBJECTS ==="
sudo useradd --system --user-group --no-create-home --home-dir /nonexistent --shell /bin/sh "$ACCOUNT"
USER_CREATED=1
sudo install -d -o root -g root -m 0755 "$TARGET"
CREATED+=("$TARGET")
sudo cp -R -- "$ROOT/penny" "$TARGET/"
sudo chown -R root:root "$TARGET/penny"
sudo chmod -R a+rX,go-w "$TARGET/penny"
sudo install -o root -g root -m 0644 "$ROOT/deployment/research/model.json" "$TARGET/model.json"
sudo install -o root -g root -m 0644 "$ROOT/deployment/research/sources.json" "$TARGET/sources.json"
sudo install -o root -g root -m 0755 "$ROOT/deployment/research/run-research" "$TARGET/run-research"
sudo install -d -o "$ACCOUNT" -g "$ACCOUNT" -m 0700 "$STATE"
CREATED+=("$STATE")
sudo install -o root -g root -m 0644 "$WORK/authorized_keys" "$AUTH"
CREATED+=("$AUTH")
sudo install -o root -g root -m 0644 "$ROOT/deployment/research/penny-research-link.conf" "$CONF"
CREATED+=("$CONF")
sudo /usr/sbin/sshd -t
sudo /usr/sbin/sshd -T -C user=penny-research-link,host=MacBookAI,addr=192.168.50.59,laddr=192.168.50.50,lport=22 > "$WORK/effective"
for setting in 'authenticationmethods publickey' 'pubkeyauthentication yes' \
    'passwordauthentication no' 'kbdinteractiveauthentication no' 'disableforwarding yes' \
    'allowtcpforwarding no' 'allowstreamlocalforwarding no' 'allowagentforwarding no' \
    'x11forwarding no' 'permittty no' 'permittunnel no' 'permituserrc no' \
    'permituserenvironment no' 'strictmodes yes' 'maxsessions 1' \
    'authorizedkeyscommand none' 'trustedusercakeys none' \
    "forcecommand $TARGET/run-research" "authorizedkeysfile $AUTH"; do
    grep -Fxi -- "$setting" "$WORK/effective" >/dev/null || {
        echo "Unexpected effective SSH rule: $setting" >&2
        exit 1
    }
done
RELOAD=1
sudo systemctl reload ssh.service
systemctl is-active --quiet ssh.service
PASSED=1
echo "RESEARCH LINK INSTALLED FOR QUALIFICATION — physical checks required"
echo "No business tasks released; MacBook qualification key retained for reconciliation."
