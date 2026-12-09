# Penny Command Center MVP

## Objective
Add a fixed 3x3 command center at `/command-center`. Keep the existing nine-lane scheduler view available at `/production`. The command center is a read-only projection of existing Hermes and brain-health endpoints; it is not a second scheduler or source of truth.

## Data contract
- Scheduler: existing normalized production snapshot v1 (`sampled_at`, `tasks`, `backlog`).
- Runtime: existing Hermes telemetry (`connection`, approved event metadata, `production`).
- Brain health: existing `penny-brain-health/v1` snapshot (`local`, `mac`, optional `qc_worker`).
- The UI derives nine tiles in memory. It does not persist duplicate task state.
- Missing or stale sources remain unknown/unavailable. Missing evidence is never represented as zero or success.
- No task body, prompt, shell command, workspace path, credential or model reasoning is rendered.

## Nine fixed panels
1. Penny current work — running scheduler assignments and Penny's existing active/idle/inactive projection.
2. Task queue — counts by admitted scheduler status; planned backlog remains unavailable until an authoritative source is connected.
3. Independent QC — review/rework/verified counts and explicit QC-worker heartbeat state.
4. Blocked — blocked task titles and assignees; reason is explicitly marked unavailable because the current safe feed excludes it.
5. Recent runtime activity — newest allowlisted Hermes event status and tool name.
6. Deliverables — artifact counts only when the scheduler feed contains verified counts; otherwise unknown.
7. Test results — unknown until authoritative CI/test-run evidence is added to the normalized feed.
8. MacBook inference endpoint — model endpoint status only; this is not a claim about MacBook host health.
9. NucBox QC server — local model health and separately registered QC-worker heartbeat.

## Display behavior
- Three equal columns by three equal rows, filling the kiosk viewport without page scrolling.
- `/command-center` serves the command center; `/production` preserves the existing nine-lane task board.
- Top-of-screen Penny and NucBox lights retain green active, grey idle, red inactive semantics.
- Each tile has a fixed size. More than three entries rotate every eight seconds with an explicit page count.
- Existing task board and Live Office remain reachable by links.
- Poll existing loopback endpoints every five seconds. No inference is used to refresh the dashboard.
- DOM content is rendered with `textContent`; no untrusted HTML is injected.

## Definition of done
- Nine tiles always render at fixed sizes on the target kiosk viewport.
- Existing scheduler board remains available at `/production`.
- Penny and NucBox status lights use existing tested projections.
- Stale transport, missing QC worker, missing artifacts and missing test evidence are clearly distinguished.
- Node tests cover projection, rotation, data gaps and privacy allowlisting; Python tests cover fresh and already-patched deployment handlers.
- Deployment uses a staged release, backs up existing files, verifies all routes and APIs, and supports rollback.
- Physical display acceptance is still required after deployment.

## Known source limitations
The current production snapshot has no blocked-reason, artifact, revision, QC verdict or test-result evidence. The current NucBox health snapshot does not register a `qc_worker`. Those tiles must remain explicitly unavailable until their authoritative producers are implemented and qualified.

## QC qualification telemetry extension (staged)

The existing nine tiles remain unchanged in layout. The QC tile references
the current examination summary, and Test Results displays measured counts
and outcome from a separate optional `qc_exam` object in `/api/hermes`.
This is not a worker heartbeat, a scheduler state, or production authorization.
The frontend rejects unexpected fields and inconsistent counts. Source
connection must be live; running samples older than 30 seconds show a stale
checkpoint rather than active work. Completed and aborted runs show the
last verified diagnostic outcome, not live worker health.

Schema `penny-qc-exam/v1`: run UUID, state (running/completed/aborted),
sampled_at and started_at epoch seconds, case_count (1 pilot or 24 full),
completed, correct, valid, grounded, critical_accepts, and current_case
(sem-001 through sem-024 while running; null otherwise). All counts must
be nonnegative integers; correct <= grounded <= valid <= completed <= total.
A full diagnostic passes only at >=95% correct, all valid/exact evidence,
and zero critical false accepts. A pilot is explicitly labeled a pilot.
The NucBox worker light still requires its independent real heartbeat.

The MacBook diagnostic runner must produce a bounded, atomically published
summary, refreshed while a case is actually outstanding, with its raw report
retained locally. Extend the existing read-only telemetry exporter/collector/API
with strict server-side validation of this allowlisted object. Do not transfer
session messages, prompts, reasoning, environment data or credentials. Never
refresh an old sample timestamp in the collector. Transport and producer
wiring, target deployment and physical screen acceptance remain outstanding.

## Two agents, one shared brain (staged revision)
The Command Center header now separately identifies Penny and MacBook QC.
The NucBox tile describes local inference and independent worker registration;
it is no longer the MacBook QC activity light. Gateway status is a separate
allowlisted sample (`agent_gateways`, penny/qc, online/parked/down/unknown and
checked_at). A successful named-profile status probe proves gateway service
registration, not model execution. An outstanding fresh diagnostic checkpoint
shows QC WORKING. Online without observed work is explicitly ONLINE, not a
claim that every QC session is idle. General profile event hooks and production
review activity telemetry still require qualification. Show queued task titles
with actual scheduler status/assignee; do not assign unknown work by inference.
Do not refresh stale source timestamps. Report resident model details, context
and GPU allocation from the dynamic read-only brain monitor.

## Selected scope (2026-12-05)

**Owner scope decision (2026-12-05):** Penny and QC use the shared MacBook `penny:latest` brain. NucBox AI is outside Project Penny. NucBox may host read-only monitoring and storage; neither local inference nor a NucBox AI reviewer is a prerequisite. Preserve its unrelated services. Historical distributed-inference work is retained but not commissioned. Independent deterministic evidence and reviewer isolation remain required; the execution host is not yet selected or qualified.
The ninth panel is a telemetry connection summary, not a third AI status. Penny's activity and QC qualification must not depend on a NucBox model or proxy heartbeat. Keep both agent lights on the production board and the Command Center.

## Binding owner requirement — 2026-12-08

The owner explicitly requires all company operations and qualification
progress to be visible on the existing physical NucBox Command Center.
This supersedes the December 5 host-scope decision above: Penny produces
on MacBook; MacBook QC orchestrates independent NucBox QC inference;
NucBox Research supplies evidence and recommendations. Keep the existing
screen, read-only task authority and production routes. No second dashboard,
queue, scheduler or inferred live state.

Extend the existing normalized telemetry and screen projections as each
remaining integration is qualified. Required operator-visible information:

- Penny, Research and QC: current assignment, actual activity, model/host,
  readiness, last observation and stale/unavailable distinction.
- Shared NucBox GPU: actual residency, admission owner, review priority,
  waiting/handoff/recovery status, and resource blockers. Do not infer an
  exclusive lease from model residency or an idle service snapshot.
- Qualification: actual full 100-case and independent acceptance results,
  correct/incorrect/grounded counts, critical false accepts, progress,
  elapsed time and separate production authorization state. Historical
  passed results must remain distinct from current service health.
- Production: authoritative queue, product titles, review/rework status,
  verified deliverables, verified revenue only when connected, Research
  recommendations and current project priorities.
- Owner attention: unresolved actionable blockers, attempted repairs and
  the specific required owner intervention; clearly red for confirmed
  blockers, unknown when evidence is absent. Routine issues stay with agents.
- Learning: verified positive/negative outcome ranks, evidence references,
  reuse and correction outcomes; no fabricated score or model-training claim.

Use bounded allowlisted telemetry only; do not render credentials, prompts,
private source text or reasoning. Keep original timestamps. Derive read-only
projections from authoritative records, not handwritten status or an extra
state database. No inference needed to refresh screen. Existing qc_exam v1
only accepts 1/24 cases; it cannot yet represent the qualified 100-case report.
Extend producer, collector, validation and rendering together, with tests.
Definition of done includes actual physical NucBox screen readback of each
new feed, with stale/disconnected/blocked conditions verified. Repository
changes or mock tests alone do not satisfy display acceptance.

### Owner-visible production queues and token usage

Owner requires visible queues for to-do, in-progress and finished work,
plus distinct QC pass and fail. Reuse the six-lane floor: TO DO (ready and
planned), IN PROGRESS (non-QC running), QC REVIEW (waiting and assigned),
REWORK, FINISHED / PASS (verified exact revision), ATTENTION (blocked or
unverified). Preserve Hermes status and task identity. A task marked done
without authenticated exact-revision independent QC is not a pass.
Display pass/fail/blocked for current matched product revisions and coverage
(number with verdicts / admitted tasks), separately from benchmark correct/
incorrect. Current snapshot counts are not cumulative review attempts; retain
historical attempts through the existing trusted receipt history, including
failed attempts preceding successful rework. Never infer failure from generic
rework or task failure. Unavailable verdict counts remain unavailable.

Add measured input/output tokens for Penny and QC; include Research on its
existing card where measured. Show latest completed inference or current task
aggregate, model, measurement timestamp and coverage; add daily totals only
from deduplicated role-attributed inference records with explicit time window.
Context capacity is not usage. Cached/reasoning token subsets must not be
added twice. Unknown/missing counters remain unknown. QC adapter/remote
client already validate prompt_eval_count and eval_count per observation;
only authenticated observations establish reported QC usage, not all attempts.
Penny/Research native Hermes token accounting must be verified at actual
installed revisions before export. Do not run a model to refresh counters.
Current UI changes mark token telemetry not connected; measured usage export,
collector/API integration and physical screen verification remain outstanding.

### Persistent color-coded footer

Owner requires an always-visible footer with green RUNNING, gray IDLE,
red DOWN and amber BLOCKED/UNKNOWN. Show Penny, QC, Research, Hermes feed
and task feed with text labels as well as lights. Connected feeds show
CONNECTED, not a claim that agents are working. Reuse validated agent
activity, do not infer idle from absent observations or infer running
from a scheduled assignment or model residency. Clear stale/unavailable
states; never retain a green light after a failed render. Extend actual
service and GPU health lights only from validated live telemetry. Physical
screen acceptance requires readable footer at target resolution with the
production floor and token/QC panels visible; verify transitions and loss
of telemetry. No second monitoring or inference workload.

### Measured usage and historical qualification projection (staged)

Native Hermes exact MacBook source a6d60eda uses session_model_usage and
sessions.profile_name; its turn_usage records native input/output usage.
Read one latest main-loop session/model route in the named profile state.db
using SQLite read-only mode, no messages or prompts. Do not treat these
counters as today's totals, speed, all requests, auxiliary usage or a live
execution state. QC MacBook route counts are orchestrator usage only. NucBox
public QC qualification separately projects the exact frozen report digest,
recomputes existing semantic verification and sums measured per-case input/
output tokens and elapsed case time (not generation-only speed). No model
call, activation or change to the qualified runtime. Optional fields:
/api/hermes agent_usage.penny/qc, /api/brains agent_usage.research and
qc_qualification. Browser validates identity, counters and freshness;
unknown when sources are missing. Python allowlist available for collector/API.
Actual state.db compatibility, active Command Center server/collector paths,
production review token history, daily aggregates, and physical deployment
remain to be established. Legacy deploy_kiosk_layout targets penny-kiosk and
hermes-kiosk-ui, both observed inactive; do not use it against the current
penny-command-center service without reconciling actual paths.

### Headless screen release acceptance

NucBox is SSH-only, with a physical display under system
penny-animation-kiosk.service. The observed service launches Cage and snap
Chromium at http://127.0.0.1:8788/. After API and asset checks, verify the
existing display process, restart that exact display service, require a new
matching PID and verify HTTP. No AI services or host reboot. Rollback must
restore previous assets and refresh the display when attempted. Owner
observed successful restart PID 3510683; physical readability not yet
verified. Future release scripts must include this remote reload step.


## Owner-directed Flex card lifecycle (2026-12-08)

One native board/task ID represents an assignment throughout its lifecycle.
The six display lanes are QUEUE, IN PROGRESS, QC REVIEW, FAIL / REWORK,
PASS, and BLOCKED / ATTENTION. A native ready task with a verified current
revision failure remains visibly in rework; a subsequent running claim moves
it to production. A fresh revision invalidates old verdicts. Only native done
with authenticated, matching independent pass evidence enters PASS. Unknown
or unverified completion is attention, not approval. Native corrections and
receipts remain authoritative; no UI state writes or duplicate task store.
Use actual measured start times and artifact counts when available. Do not
invent percentages, per-task token usage, attempts or defect reasons.
Planned backlog is distinct from admitted Hermes cards.

The repository kiosk projection is updated and has lifecycle regression cases.
The active AnimationStudio Operations server at port 8788 is a separate
existing deployment surface; inspect its current exact source and feed before
staging compatible changes. Do not assume editing the repository kiosk
updates the physical screen. Missing authoritative revision and receipt
telemetry blocks verified PASS/FAIL display; qualify and wire that source
without exporting private evidence or credentials. Verify both runtime and
physical screen after deployment.
