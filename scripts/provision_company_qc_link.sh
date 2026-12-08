#!/usr/bin/env bash
# Owner-side provisioning for the dedicated NucBox forwarding account.
# Does not modify the MacBook sshd, existing users/keys, models, or Hermes.
set -Eeuo pipefail
umask 077
test "$(uname -s)" = Linux
test "$(id -un)" = spare
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
POLICY="$ROOT/deployment/qc/penny-qc-link.conf"
ACCOUNT=penny-qc-link
CONF=/etc/ssh/sshd_config.d/90-penny-qc-link.conf
AUTH=/etc/ssh/penny-qc-link.authorized_keys
WORK=$(mktemp -d)
CREATED_USER=0
CREATED_AUTH=0
CREATED_CONF=0
RELOAD_ATTEMPTED=0
PASSED=0
cleanup() {
    rc=$?
    set +e
    if [ "$PASSED" = 0 ]; then
        echo "Provisioning stopped; rolling back only newly created NucBox objects" >&2
        if [ "$CREATED_CONF" = 1 ]; then sudo rm -f -- "$CONF"; fi
        if [ "$CREATED_AUTH" = 1 ]; then sudo rm -f -- "$AUTH"; fi
        if [ "$CREATED_USER" = 1 ]; then sudo userdel "$ACCOUNT"; fi
        if [ "$RELOAD_ATTEMPTED" = 1 ]; then
            sudo /usr/sbin/sshd -t && sudo systemctl reload ssh.service ||
                echo "ERROR: Verify restored SSH policy manually" >&2
        fi
    fi
    rm -rf -- "$WORK"
    exit "$rc"
}
trap cleanup EXIT
trap 'echo "ERROR: provisioning stopped at line $LINENO" >&2' ERR
sudo -v
systemctl is-active --quiet ssh.service
sudo /usr/sbin/sshd -t
# Never overwrite an existing service account or SSH policy.
if getent passwd "$ACCOUNT" >/dev/null || getent group "$ACCOUNT" >/dev/null; then
    echo "Dedicated account already exists; reconcile rather than overwrite" >&2
    exit 1
fi
for path in "$CONF" "$AUTH"; do
    if sudo test -e "$path" || sudo test -L "$path"; then
        echo "Existing SSH policy object: $path; reconcile rather than overwrite" >&2
        exit 1
    fi
done
test -f "$POLICY"
test -x /usr/sbin/nologin
# Obtain the NucBox host pin directly from its existing public host key,
# not from unauthenticated ssh-keyscan. Send only that public key to Mac.
HOST_PUB=$(awk 'NR==1 {print $1" "$2}' /etc/ssh/ssh_host_ed25519_key.pub)
[[ "$HOST_PUB" =~ ^ssh-ed25519\ [A-Za-z0-9+/=]+$ ]]
printf '%s\n' "$HOST_PUB" > "$WORK/host.pub"
ssh-keygen -lf "$WORK/host.pub"

echo "=== Prepare dedicated MacBook client key and NucBox host pin ==="
ssh -T -F /dev/null -i "$HOME/.ssh/penny_macbook_ed25519" \
    -o BatchMode=yes -o IdentitiesOnly=yes -o StrictHostKeyChecking=yes \
    -o ClearAllForwardings=yes -o ForwardAgent=no -o ForwardX11=no \
    -o ConnectTimeout=5 -o UpdateHostKeys=no \
    chriswilson@192.168.50.59 "bash -s -- '$HOST_PUB'" > "$WORK/client.pub" <<'MAC'
set -Eeuo pipefail
umask 077
test "$(uname -s)" = Darwin
test "$(id -un)" = chriswilson
mkdir -p "$HOME/.ssh"
test ! -L "$HOME/.ssh"
KEY="$HOME/.ssh/penny_nucbox_qc_ed25519"
KNOWN="$HOME/.ssh/penny_nucbox_qc_known_hosts"
if [ ! -e "$KEY" ] && [ ! -e "$KEY.pub" ] && [ ! -L "$KEY" ] && [ ! -L "$KEY.pub" ]; then
    /usr/bin/ssh-keygen -q -t ed25519 -N '' -C penny-qc-link -f "$KEY"
fi
test -f "$KEY" && test ! -L "$KEY"
test -f "$KEY.pub" && test ! -L "$KEY.pub"
test "$(stat -f '%Lp' "$KEY")" = 600
PUB=$(/usr/bin/ssh-keygen -y -P '' -f "$KEY" | awk '{print $1" "$2"}')
test "$PUB" = "$(awk 'NR==1 {print $1" "$2}' "$KEY.pub")"
PIN="192.168.50.50 $1"
if [ ! -e "$KNOWN" ] && [ ! -L "$KNOWN" ]; then
    (set -o noclobber; printf '%s\n' "$PIN" > "$KNOWN")
fi
test -f "$KNOWN" && test ! -L "$KNOWN"
test "$(cat "$KNOWN")" = "$PIN"
printf '%s\n' "$PUB"
MAC
CLIENT_PUB=$(cat "$WORK/client.pub")
[[ "$CLIENT_PUB" =~ ^ssh-ed25519\ [A-Za-z0-9+/=]+$ ]]
ssh-keygen -lf "$WORK/client.pub"
printf 'from="192.168.50.59",restrict,port-forwarding,permitopen="127.0.0.1:18883" %s penny-qc-link\n' \
    "$CLIENT_PUB" > "$WORK/authorized_keys"

echo "=== Install dedicated account policy, preserving existing SSH ==="
sudo useradd --system --user-group --no-create-home --home-dir /nonexistent \
    --shell /usr/sbin/nologin "$ACCOUNT"
CREATED_USER=1
sudo install -o root -g root -m 0644 "$WORK/authorized_keys" "$AUTH"
CREATED_AUTH=1
sudo install -o root -g root -m 0644 "$POLICY" "$CONF"
CREATED_CONF=1
sudo /usr/sbin/sshd -t
sudo /usr/sbin/sshd -T -C \
    user=penny-qc-link,host=192.168.50.59,addr=192.168.50.59,laddr=192.168.50.50,lport=22 \
    > "$WORK/effective"
for setting in "authenticationmethods publickey" "passwordauthentication no" \
    "kbdinteractiveauthentication no" "allowtcpforwarding local" \
    "permitopen 127.0.0.1:18883" "permitlisten none" "gatewayports no" \
    "allowstreamlocalforwarding no" "allowagentforwarding no" \
    "x11forwarding no" "permittty no" "permittunnel no" "permituserrc no" \
    "maxsessions 0" "authorizedkeysfile $AUTH" "disableforwarding no" "pubkeyauthentication yes"; do
    grep -Fxi -- "$setting" "$WORK/effective" >/dev/null || {
        echo "Unexpected effective SSH rule: $setting" >&2
        exit 1
    }
done
# Reload only after effective-policy checks; do not restart or stop SSH.
RELOAD_ATTEMPTED=1
sudo systemctl reload ssh.service
systemctl is-active --quiet ssh.service
PASSED=1
echo "DEDICATED QC LINK POLICY INSTALLED — transport test required"
echo "MacBook key and host pin are retained for retry; production remains held"
