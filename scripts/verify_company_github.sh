#!/usr/bin/env bash
# Operator-only anonymous Git read probe; no profile, credential or live service edits.
set -Eeuo pipefail
umask 077
trap 'echo "GitHub source probe failed at line $LINENO" >&2' ERR
if [[ $# != 1 || ! "$1" =~ ^[a-f0-9]{40}$ ]]; then
    echo "Usage: $0 approved-40-character-commit" >&2
    exit 2
fi
REV="$1"
WORK="$(mktemp -d)"
trap 'rm -rf -- "$WORK"' EXIT
mkdir -m 700 "$WORK/home" "$WORK/config"
# No ambient credential helpers, SSH agent, inherited Git config or proxy secrets.
GIT="$(command -v git)"
git_read() {
    env -i PATH="$PATH" HOME="$WORK/home" XDG_CONFIG_HOME="$WORK/config" \
        GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null GIT_TERMINAL_PROMPT=0 \
        "$GIT" -c credential.helper= -c http.followRedirects=false \
        -c protocol.file.allow=never -c protocol.ext.allow=never "$@"
}
git_read init --bare -q "$WORK/source"
git_read -C "$WORK/source" fetch --quiet --no-tags --depth=1 \
    https://github.com/cbw29512/projectpenny.git "$REV"
[[ "$(git_read -C "$WORK/source" rev-parse 'FETCH_HEAD^{commit}')" == "$REV" ]]
for DOC in PENNY_OPERATING_RULES NUCBOX_QC_OPERATING_RULES RESEARCH STANDARDS LEARNING; do
    git_read -C "$WORK/source" show "$REV:docs/profiles/$DOC.md" > "$WORK/$DOC.md"
    [[ -s "$WORK/$DOC.md" ]]
done
printf '{"schema":"penny.github-read-probe/v1","revision":"%s","status":"passed","anonymous_read":true,"role_sandbox_verified":false,"write_authorized":false}\n' "$REV"
