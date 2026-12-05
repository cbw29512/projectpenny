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
