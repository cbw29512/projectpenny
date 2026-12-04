# Production and independent QC MVP v0.1

## Objective
A private, unattended operations dashboard on the existing Chromium kiosk. Mac production and independent NucBox QC are separate roles. This extends the Constitution, scheduler and data schema; it does not replace existing business/financial records or implement a second scheduler.

## Definition of done
- Show all admitted Hermes tasks by board and status, and approved but unadmitted backlog distinctly. No fake queue entries. Include blocked reasons, assignee, run ID, task title, elapsed and deadline where reported, completion history.
- Show live activity separately from scheduler state and actual output evidence. Heartbeats and tool returns are not progress. Stale transport and old events are distinct from idle. Do not claim a stall solely from a long inference.
- Show artifact existence, revision/digest and verification result; a file's presence is not proof of correctness. Unknown values stay unknown.
- Independent QC tests exact submitted revision and contract, returns pass/fail/blocked plus evidence. Only matching independent pass and scheduler completion enter verified Done; scheduler done without QC is unverified. Changed revision invalidates previous review.
- Existing loopback-only kiosk, restricted SSH exporter, atomic collector, no new public listener, no SSH authority for kiosk, no automatic task mutations. Existing local deployment modifications must be preserved.
- Poll board/activity/artifacts about 10 seconds; local clock rendering 1 second; stale after 45 seconds (initial thresholds). Restart/reboot recovery and physical display acceptance required.
- Model/provider configurable for QC; record actual model digest/config per run. No paid inference or model replacement without owner approval. Deterministic tests first; model handles semantic review. Benchmark using known-good and intentionally defective submissions. Existing local services remain intact; measure memory, throughput and interference before selection.

## Work stages
M01 contract and pure board projection with unit tests.
M02 inspect deployed exporter and installed Hermes read-only JSON support; add bounded normalized task metadata to existing restricted exporter. No unrestricted commands supplied by client. Keep legacy telemetry compatible, no private bodies/prompts/logs/credentials. Verify actual task/session association using authoritative run metadata.
M03 extend existing collector and API, atomic writes, validate schema and timestamps, stale handling; no SSH in kiosk.
M04 integrate tested Scrum view into existing layout. Distinct source and QC freshness. Use textContent, no unsafe HTML. Preserve original dashboard panels as secondary view.
M05 admit approved learning backlog using existing scheduler with dependencies and idempotency, subject to existing capacity. Do not unblock obsolete tasks or dispatch downstream tasks before QC acceptance.
M06 qualify QC model and separate reviewer identity. Deterministic evidence plus semantic review, exact revision. No auto-release. Set up bounded review handoff; failed review returns defects to production.
M07 qualification: test running/blocked/idle/rework/done/unverified states, stale SSH, malformed snapshots, mismatch review, restart, browser viewport and physical screen. Capture rollback and deploy only qualified changes.

## Logic
Read scheduler metadata -> read artifact evidence and QC verdicts -> validate and atomically publish -> project board -> render. No inference for routine monitoring. If a source fails, label unavailable or stale; don't promote cards or infer success. QC may propose changes but cannot edit the submission it reviews. Owner authorizes publishing, spending, permissions and model changes.

## Test requirements
Malformed inputs and duplicates fail closed, stale sources do not show live progress, unknown status visible, pending backlog separate, zero artifacts distinguished from missing evidence, review revision mismatch and same-agent approval rejected, completed without matching QC never verified Done. Test non-overlapping polling and absence of mutating calls, security restrictions and rollback. Split new modules over 150 lines.

## Current blockers
Deployed telemetry additions are not present in the public main branch. Reconcile exact local exporter, collector, API and frontend before deployment. Installed Hermes list/show JSON options and run metadata need verification. QC model selection, review transport and physical display not yet qualified. Public repository must not contain real host addresses, private task metadata, keys or credentials.
