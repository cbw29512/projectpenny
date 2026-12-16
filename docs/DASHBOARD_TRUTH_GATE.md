# Owner dashboard evidence gate (candidate)

Extend the existing NucBox command center, not the production runtime.

## Data schema and state logic

The existing read-only SSH feed changes from penny-native-cards/v3 to v4.
Each card retains its native fields and adds:
- claim: none, recorded, inconsistent, or unknown. A recorded claim only
  confirms a matching unended task_runs row. It is NOT a worker heartbeat.
- last_run: null (no verified terminal outcome available), or
  {id: positive integer, ended_at: UNIX seconds, outcome: bounded code,
  source: outcome | status | unknown}. Use the latest ended run for that task,
  not the newest claim. Never export raw error messages, session contents or paths.

Both fields are sampled within the same read-only native DB transaction.
Unrecognized native outcome codes are unknown; a fresh database reading is
not proof of liveness. No rendering, progress %, or actual active model is
claimed without separate evidence. The display labels completed board tasks
as recorded, not owner-approved; historic QC receipts are historical only.
The dashboard scopes counts to penny-business, not all assignments.

Definition of done: stage the changes against the known v3 production reader,
validate both Python and JS, verify fixtures for a timed-out run, current
claims, absent evidence, stale feeds and owner approval distinction. Live
acceptance additionally requires comparing the served v4 API and kiosk
against the MacBook's native board. No worker, policies or task mutations.

## Owner/NucBox preflight (read-only first)

On NucBox, inspect the running service and scope before staging:

    systemctl --user show penny-command-center.service -p ActiveState -p WorkingDirectory -p ExecStart
    curl -fsS --max-time 10 http://127.0.0.1:8788/api/status | python3 -c 'import json,sys; f=json.load(sys.stdin).get("company_metrics",{}).get("production_cards"); print("Board feed schema:",f.get("schema") if isinstance(f,dict) else "unavailable")'
    grep -o 'penny-native-cards/v[0-9]' "$HOME/.local/share/penny-command-center/studio/active_company_cards.py" | sort -u

From a checkout of this branch, run the targeted fixture tests:

    python3 -m unittest discover -s tests -p test_owner_dashboard_truth.py -v
    node --test tests/owner-dashboard-truth.test.mjs

Stage only (no live changes):

    WORK=$(mktemp -d "$HOME/penny-truth-stage.XXXXXXXX")
    python3 scripts/stage_owner_dashboard_truth.py --root "$HOME/.local/share/penny-command-center" --work "$WORK"

If the installed source refuses staging, collect the version and exact error.
Do not bypass the source guard. Use a fresh work directory for any later
explicit apply operation; active_screen_install backs up both originals and
supports restore. A service restart and browser refresh are separate steps,
and must be verified before claiming a live deployment. Compare native task
IDs, status, claim and latest terminal run with the served v4 projection.
If the current production assignments are not in penny-business, connect
the actual owner assignment feed separately; do not assert zero active jobs.

This gate does not verify other dashboard routes, financial metrics, artifacts,
actual render processes, or the public website. Those still require live
source reconciliation. It does not ingest raw worker failure logs, change
permissions, or change retries.

## Current installed v4 compatibility correction

The live v4 feed already exists and includes validated MacBook memory
and expanded owner backlog. Do NOT run the older v3-to-v4 staging
command above on it. The v5 reader candidate in
`scripts/dashboard_truth_v5_reader.py` preserves those v4 extensions
and adds the same claim / last_run evidence. Its migration was tested
against the captured v4 source prefix and synthetic fixtures.

Pending before install: inspect the active JavaScript renderer and
all v4 schema consumers, wire and qualify v5 on both sides, verify the
actual native run schema and reconcile the served data. The older
v3 staging script remains historical and is NOT a v5 installer.

## v5 integrated candidate

The inspected live v4 frontend has two schema checks and calls its
existing `pennyRenderMacMemory` helper. The v5 stage narrowly retires
the two card/company renderers, retains all unrelated code and the
dedicated memory helper, and changes the schema guards. The new summary
displays Penny's last measured session (not current-model activity),
the latest ended business-board run, and Chris as final QC. No task
status is treated as proof of active rendering or owner approval.

Run from a checkout on the NucBox, using a new private work directory:

    WORK=$(mktemp -d "$HOME/penny-truth-v5.XXXXXXXX")
    python3 -B scripts/deploy_owner_dashboard_truth_v5.py --root "$HOME/.local/share/penny-command-center" --work "$WORK" --apply

Before any write, this command verifies the v4 endpoint, stages both
files, syntax-checks the complete JS, and invokes the existing pinned
SSH collector with the staged reader (read-only). It refuses to install
if the actual Garden terminal run is absent/unrecognized or previously
available memory telemetry is lost. With --apply it uses the established
hash-checked backup installer, restarts only penny-command-center.service,
and verifies fresh v5 API evidence and exact served JS bytes; any failure
after install triggers rollback of both files and a dashboard-only restart.
Without --apply it performs the same live preflight but makes no changes.

Physical browser refresh and visual inspection remain separate acceptance.
Other dashboard pages, live worker heartbeats, generation progress,
financial transactions and artifact hashes remain outside this gate.
