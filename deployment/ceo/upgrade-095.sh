#!/usr/bin/env bash
# One release-specific Maker operation. Never schedule this script.
set -euo pipefail
umask 077

SHA=e46ddbdac9ea26bb55410d07359bd575d1fddf23
RUN=46355724343
BASE="$HOME/.local/share/penny"
REPO="$BASE/release"

fail() { printf 'CEO upgrade refused: %s\n' "$*" >&2; exit 1; }

[[ "${1:-}" == "--apply" && $# == 1 ]] || fail "explicit --apply required"
[[ "$(id -un)" == spare ]] || fail "run as the existing NucBox operator"
command -v gh >/dev/null || fail "authenticated GitHub CLI required for CI gate"
# Pin both the commit and workflow result; no bypass for unavailable CI.
CI=$(gh run view "$RUN" --repo cbw29512/projectpenny \
    --json headSha,status,conclusion \
    --jq '[.headSha,.status,.conclusion] | join(" ")')
[[ "$CI" == "$SHA completed success" ]] || fail "exact release not fully certified"
git -C "$REPO" fetch origin feature/bounded-scheduler-core
git -C "$REPO" cat-file -e "$SHA^{commit}"
TMP=$(mktemp -d "$BASE/ceo-upgrade-XXXXXX")
trap 'rm -rf -- "$TMP"' EXIT
for f in 093_ceo_plan.sql 094_ceo_journal_review.sql 095_ceo_daily_report.sql; do
    git -C "$REPO" show "$SHA:migrations/$f" > "$TMP/$f"
    [[ "$(head -n 1 "$TMP/$f")" == "BEGIN;" &&
       "$(tail -n 1 "$TMP/$f")" == "COMMIT;" ]] || fail "unexpected migration envelope"
done

# Preserve a fresh, private recovery artifact before any schema change.
sudo -v
mkdir -p "$BASE/backups"
BACKUP=$(mktemp --suffix=.dump "$BASE/backups/penny-preceo-live-$(date +%Y%m%d_%H%M%S)-XXXXXX")
sudo -u postgres pg_dump --format=custom penny > "$BACKUP"
test -s "$BACKUP"
pg_restore --list "$BACKUP" >/dev/null
sha256sum "$BACKUP"

# One transaction for all three migrations and the reviewed grants.
# Same inference advisory lock and scheduler row lock used by Penny.
{
cat <<'SQL'
BEGIN;
SET LOCAL search_path TO public,pg_catalog,pg_temp;
SET LOCAL lock_timeout='5s';
SET LOCAL statement_timeout='30s';
DO $guard$
DECLARE ctl scheduler_control%ROWTYPE; gate inference_runtime%ROWTYPE; t text;
BEGIN
 IF current_database()<>'penny' OR current_user<>'postgres' THEN
  RAISE EXCEPTION 'wrong database or operator';
 END IF;
 IF NOT pg_try_advisory_xact_lock(724390581215032::bigint) THEN
  RAISE EXCEPTION 'inference lock busy';
 END IF;
 SELECT * INTO ctl FROM scheduler_control WHERE singleton FOR UPDATE;
 IF NOT FOUND OR ctl.paused THEN RAISE EXCEPTION 'scheduler unavailable or paused'; END IF;
 SELECT * INTO gate FROM inference_runtime WHERE singleton FOR UPDATE;
 IF NOT FOUND OR NOT gate.enabled OR gate.uncertain OR gate.cycle_token IS NOT NULL THEN
  RAISE EXCEPTION 'inference requires recovery or is busy';
 END IF;
 IF EXISTS(SELECT 1 FROM work_task WHERE state IN ('queued','running'))
 OR EXISTS(SELECT 1 FROM shop_edit_permit) THEN
  RAISE EXCEPTION 'work or shop permit outstanding';
 END IF;
 IF to_regclass('public.shop_edit_applied') IS NULL THEN
  RAISE EXCEPTION 'prior shop migration missing';
 END IF;
 FOREACH t IN ARRAY ARRAY['ceo_plan_task','ceo_plan_dispatch','ceo_journal_review',
  'ceo_journal_withdrawal','ceo_daily_report','ceo_daily_withdrawal'] LOOP
  IF to_regclass('public.'||t) IS NOT NULL THEN RAISE EXCEPTION 'CEO table already exists: %',t; END IF;
 END LOOP;
END;
$guard$;
SQL
for f in 093_ceo_plan.sql 094_ceo_journal_review.sql 095_ceo_daily_report.sql; do
    sed '1d;$d' "$TMP/$f"
    printf '\n'
done
cat <<'SQL'
GRANT SELECT, INSERT ON public.ceo_plan_task,public.ceo_plan_dispatch,
 public.ceo_journal_review,public.ceo_journal_withdrawal,
 public.ceo_daily_report,public.ceo_daily_withdrawal TO penny_rehearsal;
DO $audit$
DECLARE r record; t text;
BEGIN
 FOREACH t IN ARRAY ARRAY['ceo_plan_task','ceo_plan_dispatch','ceo_journal_review',
  'ceo_journal_withdrawal','ceo_daily_report','ceo_daily_withdrawal'] LOOP
  IF NOT has_table_privilege('penny_rehearsal','public.'||t,'SELECT')
     OR NOT has_table_privilege('penny_rehearsal','public.'||t,'INSERT')
     OR has_table_privilege('penny_rehearsal','public.'||t,'UPDATE,DELETE,TRUNCATE') THEN
   RAISE EXCEPTION 'unexpected operator privilege: %',t;
  END IF;
  FOR r IN SELECT oid,rolname FROM pg_roles WHERE rolname LIKE 'penny%'
   AND rolname<>'penny_rehearsal' AND NOT rolsuper LOOP
   IF has_table_privilege(r.oid,'public.'||t,'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
      OR has_any_column_privilege(r.oid,'public.'||t,'SELECT,INSERT,UPDATE,REFERENCES') THEN
    RAISE EXCEPTION 'unexpected CEO privilege: % on %',r.rolname,t;
   END IF;
  END LOOP;
 END LOOP;
END;
$audit$;
COMMIT;
SQL
} > "$TMP/upgrade.sql"

sudo -u postgres psql -X -d penny -v ON_ERROR_STOP=1 < "$TMP/upgrade.sql"

# No service restarts. This output confirms schema, not autonomous operation.
echo "CEO schema committed; backup: $BACKUP"
sudo -u postgres psql -X -d penny -v ON_ERROR_STOP=1 <<'SQL'
BEGIN READ ONLY;
SET LOCAL ROLE penny_rehearsal;
SELECT count(*) AS ceo_plans FROM public.ceo_plan_task;
SELECT count(*) AS daily_reports FROM public.ceo_daily_report;
SELECT state,count(*) FROM public.work_task GROUP BY state;
ROLLBACK;
SQL
systemctl is-active penny-isolated-inference.timer
