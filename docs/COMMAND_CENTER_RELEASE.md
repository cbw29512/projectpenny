# Command Center release rehearsal — Maker approval required

This is a candidate runbook, not installation authority or hardware certification.
Source baseline: 2f6a49e7a57e35fa830bb1017e7e96c2c6312c5b, CI 46358649857 (success).
For any later revision require successful CI for that exact SHA. Keep the website,
payments, outbound bridge and unrelated services unchanged.

## 1. Read-only inventory and private staging

From the approved LAN desktop, SSH using the previously verified host key.
On NucBox, from the existing Penny Git checkout (not the live service directory):

```bash
set -euo pipefail
umask 077
REV=2f6a49e7a57e35fa830bb1017e7e96c2c6312c5b
git fetch origin feature/bounded-scheduler-core
git cat-file -e "$REV^{commit}"
git merge-base --is-ancestor "$REV" origin/feature/bounded-scheduler-core
BASE="$HOME/.local/share/penny"
STAGE=$(mktemp -d "$BASE/command-center-${REV:0:7}-XXXXXXXX")
git archive "$REV" | tar -xf - -C "$STAGE"
printf 'Candidate: %s\nRevision: %s\n' "$STAGE" "$REV"
systemctl --user list-units --all 'penny*' --no-pager
systemctl list-units --all 'penny*' --no-pager
ss -ltn
cd "$STAGE"
"$BASE/venv/bin/python" -E -s -B -m penny.runtime.preflight_cli
"$BASE/venv/bin/python" -E -s -B -m penny.runtime.operator --config "$HOME/.config/penny/operator.json" status
```

Stop on missing paths, unexpected revision, dependency failure or uncertainty.
Do not install dependencies into the live venv. Inventory the actual kiosk
server and HDMI browser launcher, service identity, protected release path,
config path and previous release. Record these privately; never copy credentials
or unredacted service environment into reports. No service changes in this step.
Preflight collection success is not readiness.

## 2. Backup and restore rehearsal (separate Maker authorization)

Before any live change, identify the actual database and migration history.
The repository has migrations through 095 at the baseline; do not assume
production is at 079 or that rerunning all SQL is safe. The test fixture is not
a production migration runner. Record the exact unapplied contiguous suffix,
checksums, ownership, ACLs and the separately provisioned roles/routines.
If history cannot be established, stop.

Use the existing trusted database administrator, never the kiosk credentials.
The following example is only for a confirmed local PostgreSQL database named
penny and local peer-authenticated postgres administrator. Confirm free space,
backup custody and database identity first. No passwords in shell arguments.

```bash
set -euo pipefail
umask 077
BACKUP=$(mktemp -d "$HOME/penny-backup-XXXXXXXX")
sudo -u postgres pg_dump -Fc --dbname=penny > "$BACKUP/penny.dump"
sudo -u postgres pg_dumpall --globals-only > "$BACKUP/globals.sql"
pg_restore --list "$BACKUP/penny.dump" > "$BACKUP/contents.txt"
(cd "$BACKUP" && sha256sum penny.dump globals.sql contents.txt > SHA256SUMS)
CLONE="penny_upgrade_$(date -u +%Y%m%d_%H%M%S)"
sudo -u postgres createdb --template=template0 "$CLONE"
sudo -u postgres pg_restore --exit-on-error --single-transaction --dbname="$CLONE" < "$BACKUP/penny.dump"
printf 'Private backup: %s\nRehearsal DB: %s\n' "$BACKUP" "$CLONE"
```

The globals file can contain password hashes: keep it private and never replay
it onto the shared live cluster. The clone shares cluster roles; role creation,
membership or global role changes require a separately isolated PostgreSQL
instance. Do not apply provisioning scripts blindly to this clone. Verify
restored row counts, ownership, ACLs and application invariants against the
backup snapshot; a successful restore command alone is insufficient.
Preserve previous release, service definitions, private configs and any
external artifact storage in protected backups. Record restore duration.

Apply only the reviewed pending migration suffix to the disposable clone,
in order, with psql -X -v ON_ERROR_STOP=1 and an explicit clone database.
Do not wrap migrations containing their own BEGIN/COMMIT in an outer
transaction. Stop on first failure; never continue a partially applied suffix.
Record each successful file checksum. No live migration command is authorized.

## 3. Restricted database and HTTP acceptance

On the restored/migrated clone, inspect the actual kiosk_snapshot owner and
its SELECT access to business_performance_rank (080) and the three sticker
dependencies (083). Those migrations grant the owner, not the kiosk login.
Verify using the actual dedicated kiosk login and a protected clone-specific
config, not SET ROLE alone or an operator DSN. Use a read-only transaction:

```sql
BEGIN READ ONLY;
SELECT current_user, current_database();
SELECT snapshot ?& ARRAY['sampled_at','think_events','business_rank',
 'candidate_queue','finance','business_board'] AS required_keys
FROM public.kiosk_snapshot;
SELECT has_table_privilege(current_user,'public.business_performance_rank','SELECT'),
       has_table_privilege(current_user,'public.work_task','SELECT'),
       has_table_privilege(current_user,'public.vault_entry','SELECT'),
       has_table_privilege(current_user,'public.workshop_sticker_artifact','SELECT');
ROLLBACK;
```

Require one true projection row and all four direct privileges false.
Also inspect inherited memberships, PUBLIC grants, schema CREATE, effective
routine EXECUTE and all non-projection relations; reject unexpected privileges,
superuser, bypass RLS, owner membership or write access. Check column grants
as well as table grants. These sample queries are not an exhaustive ACL audit.
Use the existing tests and LOCAL_KIOSK contract for privacy and negative cases.

The candidate kiosk module binds only 127.0.0.1:18787 and has no port override.
Do not start a second instance on the production host while that port is in use.
Use an isolated rehearsal host/namespace with its own database connectivity
or a separately authorized maintenance window. From the staged release run
the existing module with its restricted clone config. Verify:

```bash
curl --fail --silent --show-error http://127.0.0.1:18787/api/state | python3 -c 'import json,sys; d=json.load(sys.stdin); assert all(k in d for k in ("sampled_at","think_events","business_rank","finance")); print("projection keys present")'
curl --silent --output /dev/null --write-out '%{http_code}\n' -H 'Host: invalid.example' http://127.0.0.1:18787/api/state
```

Require HTTP 200 and 403 respectively; inspect loopback binding, asset loads,
unknown routes, rejected cross-origin reads and absence of mutating endpoints.
Never expose the private snapshot publicly.

## 4. Cutover and rollback gate

Only after clone acceptance and separate Maker authorization: record previous
service states; drain active Penny work; stop only confirmed Penny admission
timers and close gates using OPERATOR_CONTROLS.md. Verify no active lease or
upstream generation. Do not stop Ollama, Frigate, Hermes or shared PostgreSQL.
Take a fresh consistent backup and repeat the reviewed migration plan.
Switch only the confirmed protected kiosk release and restart only its
confirmed service/browser. Do not widen filesystem permissions. Exact service
names, paths and migration suffix must be recorded from step 1 before approval;
they are not guessed here. Keep inference and outbound gates closed until
independently authorized.

If any check fails, stop the candidate kiosk and preserve logs. Revert to the
recorded previous release only if its compatibility with the migrated schema
was proven on the clone. Otherwise keep Penny stopped and rehearse database
restoration to a new database before any authorized live restore. Never drop
the live database or replay cluster globals as an automatic rollback. Preserve
post-backup records for reconciliation. Reopening gates is a separate decision.

## 5. Physical acceptance and evidence record

Record revision, CI run, UTC timestamps, reviewer, migration checksums, backup
hash and restore duration, actual role audit, service identities, previous
release and rollback result. Keep evidence private. Each gate is pass, fail
or unavailable, with evidence; unavailable blocks certification.

On the actual HDMI screen verify enlarged Think, timestamped real decision
summaries, two-second polling and honest stale/offline state; Scrum persistent
family rankings and exactly one point per distinct successful measured trial;
pending drafts separate from active work; no fabricated earnings; actual
reconciled money, million-dollar progress and next hardware funding goal.
Verify no clipping at actual resolution. Exercise real moderated Talk Q&A
only through an existing authorized path. The read-only kiosk itself has no
Talk submission route: absent integration is a blocker, not a passed test.
Do not create fake production measurements to test the display.

A passing display does not certify the private sticker cycle, genuine research,
autonomous planning, financial reconciliation, model competency, restart
recovery or 72-hour soak. Track those separately in MVP.md. No soak or public
website activation without separate Maker authorization.
