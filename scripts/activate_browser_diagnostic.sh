#!/usr/bin/env bash
# Owner-only activation of the dedicated diagnostic route, never a task release.
set -Eeuo pipefail
umask 077
[[ $# = 3 && $1 =~ ^[0-9a-f]{40}$ ]]
REV="$1"
PUB="$2"
SOURCE="$3"
ACCOUNT=penny-browser-link
TARGET=/opt/penny-browser-link
CONF=/etc/ssh/sshd_config.d/92-penny-browser-link.conf
AUTH=/etc/ssh/penny-browser-link.authorized_keys
RULE=/etc/sudoers.d/penny-browser-link
WORK="$(mktemp -d)"
CREATED=()
RELOAD=0
PASSED=0
cleanup() {
    local rc=$?
    set +e
    if [[ "$PASSED" = 0 ]]; then
        for path in "${CREATED[@]}"; do sudo rm -f -- "$path" || echo "Rollback failed: $path" >&2; done
        if [[ "$RELOAD" = 1 ]]; then
            sudo /usr/sbin/sshd -t && sudo systemctl reload ssh.service ||
                echo "ERROR: verify restored SSH policy" >&2
        fi
    fi
    rm -rf -- "$WORK"
    exit "$rc"
}
trap cleanup EXIT
trap 'echo "ERROR: Browser activation stopped at line $LINENO" >&2' ERR
[[ "$(uname -s)" = Linux && "$(id -u)" != 0 ]]
/usr/bin/python3 -I -B -c 'import ipaddress,sys; assert str(ipaddress.IPv4Address(sys.argv[1]))==sys.argv[1]' "$SOURCE"
sudo -v
[[ "$(sudo cat "$TARGET/revision")" = "$REV" ]]
[[ "$(getent passwd "$ACCOUNT" | cut -d: -f6)" = /home/penny-browser-link ]]
[[ "$(id -Gn "$ACCOUNT")" = "$ACCOUNT" ]]
for path in "$TARGET" "$TARGET/held" "$TARGET/run-browser" "$TARGET/isolated-browser" "$TARGET/isolated-browser-root" "$TARGET/held/penny-browser-link.conf" "$TARGET/held/penny-browser-link.sudoers"; do
    sudo test ! -L "$path"
    [[ "$(sudo stat -c %u "$path")" = 0 ]]
    mode="$(sudo stat -c %a "$path")"
    (( (8#$mode & 0022) == 0 ))
done
for path in "$CONF" "$AUTH" "$RULE"; do
    if sudo test -e "$path" || sudo test -L "$path"; then
        echo "Existing activation object; reconcile first: $path" >&2
        exit 1
    fi
done
[[ -f "$PUB" && ! -L "$PUB" ]]
[[ "$(wc -c < "$PUB")" -le 1024 ]]
[[ "$(awk 'END {print NR}' "$PUB")" = 1 ]]
KEY="$(awk 'NR==1 {print $1,$2}' "$PUB")"
[[ "$KEY" =~ ^ssh-ed25519\ [A-Za-z0-9+/=]+$ ]]
printf '%s\n' "$KEY" > "$WORK/key.pub"
ssh-keygen -lf "$WORK/key.pub"
printf 'from="%s",restrict %s penny-browser-link\n' "$SOURCE" "$KEY" > "$WORK/authorized_keys"
sudo /usr/sbin/visudo -cf "$TARGET/held/penny-browser-link.sudoers"
sudo /usr/sbin/sshd -t
systemctl is-active --quiet ssh.service
sudo install -o root -g root -m 0440 "$TARGET/held/penny-browser-link.sudoers" "$RULE"
CREATED+=("$RULE")
sudo /usr/sbin/visudo -c
sudo install -o root -g root -m 0644 "$WORK/authorized_keys" "$AUTH"
CREATED+=("$AUTH")
sudo install -o root -g root -m 0644 "$TARGET/held/penny-browser-link.conf" "$CONF"
CREATED+=("$CONF")
sudo /usr/sbin/sshd -t
sudo /usr/sbin/sshd -T -C "user=$ACCOUNT,host=penny-reviewer,addr=$SOURCE" > "$WORK/effective"
for setting in 'authenticationmethods publickey' 'pubkeyauthentication yes' \
    'passwordauthentication no' 'kbdinteractiveauthentication no' 'disableforwarding yes' \
    'allowtcpforwarding no' 'allowstreamlocalforwarding no' 'allowagentforwarding no' \
    'x11forwarding no' 'permittty no' 'permittunnel no' 'permituserrc no' \
    'permituserenvironment no' 'strictmodes yes' 'maxsessions 1' \
    'authorizedkeyscommand none' 'trustedusercakeys none' \
    "forcecommand $TARGET/run-browser" "authorizedkeysfile $AUTH"; do
    grep -Fxi -- "$setting" "$WORK/effective" >/dev/null || {
        echo "Unexpected effective SSH rule: $setting" >&2
        exit 1
    }
done
# Verify delegation policy without running a browser or a privileged shell.
sudo -l -U "$ACCOUNT" "$TARGET/isolated-browser-root" >/dev/null
if sudo -l -U "$ACCOUNT" "$TARGET/isolated-browser-root" extra >/dev/null 2>&1 ||
   sudo -l -U "$ACCOUNT" /bin/sh >/dev/null 2>&1; then
    echo "Excess privilege delegation" >&2
    exit 1
fi
RELOAD=1
sudo systemctl reload ssh.service
systemctl is-active --quiet ssh.service
PASSED=1
echo "DIAGNOSTIC ROUTE ACTIVATED: $REV"
echo "Physical qualification required; no production task released."
