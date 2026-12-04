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

## AI status indicators
The production header shows two independently polled indicators. Green means an active worker signal, grey means a healthy worker waiting for work, and red means unavailable, failed, or not registered. The light must never infer QC activity from Ollama being installed or a model being loaded.

- Penny uses the existing Hermes telemetry plus the normalized production task list. A running scheduler assignment or a recent active Hermes event is green. A fresh telemetry connection with a completed/ended session and no running assignment is grey. Stale/unavailable telemetry or a failed/interrupted session is red. Long-running assignments remain green through scheduler state even when model inference emits no intermediate event.
- NucBox QC requires an explicit `qc_worker` heartbeat in the brain-health snapshot. The record must include `status` and integer `checked_at` (Unix seconds). Fresh active/running/processing states are green; fresh ready/standby/idle states are grey; missing, stale, failed, or unavailable worker records are red. The generic `local.status=ready` field proves only inference availability and is not proof that the QC worker exists. Until the QC worker publishes this record, its indicator correctly remains red with an explanatory detail.
- Health polling is read-only and uses existing loopback endpoints. The browser never starts inference or mutates task state. Status projections are pure functions with unit tests.

## Test requirements
Malformed inputs and duplicates fail closed, stale sources do not show live progress, unknown status visible, pending backlog separate, zero artifacts distinguished from missing evidence, review revision mismatch and same-agent approval rejected, completed without matching QC never verified Done. Test non-overlapping polling and absence of mutating calls, security restrictions and rollback. Split new modules over 150 lines.

## Current blockers
Deployed telemetry additions are not present in the public main branch. Reconcile exact local exporter, collector, API and frontend before deployment. Installed Hermes list/show JSON options and run metadata need verification. QC model selection, review transport and physical display not yet qualified. Public repository must not contain real host addresses, private task metadata, keys or credentials.

## Autonomous operation — mandatory release gate
Owner sets direction, tunes behavior and approves consequential actions; owner is not a routine dispatcher, tester, reviewer, log analyst, or recovery operator. All permitted work must progress unattended, including overnight, within bounded resource and security limits.

- Penny selects the next dependency-ready approved task, implements, tests, fixes and submits immutable evidence. QC independently claims the review, verifies the exact revision and contract, and returns actionable findings or a verified pass. A failed review automatically schedules bounded rework; a pass unlocks eligible successors. No self-approval, fabricated tests, or release without authorization.
- A deterministic supervisor uses the existing Hermes scheduler and durable run records; it reconciles task/review state at startup, detects missed heartbeats, deadlines and lack of output, and uses idempotent handoffs. It may recover only through preauthorized, tested paths. Retries require a changed condition; repeated identical failures circuit-break instead of looping. Do not broaden permissions, bypass Glassbox, kill unrelated services, change models or spend money automatically.
- A blocked task records a concrete cause, attempted remedies and required decision. Independent eligible work continues within capacity; dependent work waits. A shared infrastructure failure blocks affected tasks rather than consuming inference on repeated attempts.
- The physical dashboard reports authoritative queue, worker/transport freshness, artifact and test evidence, QC results, retry budget, blocker and next eligible action. Reports summarize actual outcomes rather than require manual log reading. No inference for dashboard refresh.
- Owner intervention is limited to direction and tuning, unresolved capability/security blockers, new permissions, costs, public releases and other actions requiring explicit approval. Routine tests, review, retries, handoffs, bookkeeping and restart recovery must not require owner input.
- Qualify with an unattended 24-hour run: multiple dependent tasks including at least one deliberate QC failure and automatic rework, a worker interruption and safe recovery, a blocked dependency with other eligible work, stale transport and reconnect, restart of monitoring, no duplicate execution or unapproved external actions. Record actual evidence, resource use, completed tasks and all interventions. Any routine manual intervention fails this gate; a genuine approval request is recorded separately. Twenty-four hours is an initial qualification target, not proof of indefinite reliability.

## Autonomous opportunity discovery and implementation
Penny is responsible for identifying commercially useful work as well as executing founder-supplied ideas. Founder suggestions enter the same durable opportunity pipeline, with explicit founder priorities respected. Within approved business scope, Penny may research public information using permitted tools, compare alternatives, identify a customer problem, assess evidence of demand, competition, costs, licensing and feasibility, and propose a bounded experiment. Clearly distinguish observed evidence from estimates and hypotheses.
- Use the existing opportunity, experiment and task records; no parallel scheduler. Deduplicate opportunities against active and historical work. Record evidence references, target customer, proposed deliverable, acceptance criteria, estimated resource use and stop condition.
- Admit reversible, zero-additional-cost research and local prototypes automatically only when covered by owner-approved policy, dependencies, capacity and security controls. Do not treat permission to research as permission to publish, spend, contact customers, change credentials or enter agreements.
- Prioritize completing and measuring worthwhile existing work over endlessly generating new ideas. Reserve bounded research capacity when production has eligible work; when blocked, select independent authorized work rather than repeatedly retrying the same failure.
- Every prototype enters the same independent QC and rework workflow. Record actual results and limitations in the experiment ledger. Revenue, demand and customer outcomes remain unverified until supported by evidence. Owner can adjust priorities, constraints and evaluation criteria without manually dispatching tasks.
- Extend unattended qualification to include an agent-originated opportunity, documented research, deduplication, policy-gated admission, prototype, independent QC and recorded outcome. Reject ideas outside policy without executing them; route consequential decisions for owner approval.
