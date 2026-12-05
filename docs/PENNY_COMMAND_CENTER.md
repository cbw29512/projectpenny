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
