# Unit-level production floor contract

Status: owner-directed design, not commissioned. The 300-page monster coloring
book is an example, not authorization to start that product. Hermes is the sole
scheduler and task-state authority. Owner-corrected 2026-12-09 target:
MacBook Penny produces and independent MacBook QC reviews. NucBox Research
collects evidence; Little Brother provides read-only telemetry and recovery.
Preserve historical remote QC evidence and held policy until the local route
is independently qualified and explicitly reconciled. The kiosk must not
depend on inference.

## Definition of done

- Show actual project, active unit, operation and measured progress for each
  agent, queued units, review queue, accepted units and actionable defects.
- One durable unit ID per page, puzzle, episode or equivalent deliverable.
  Count each independently accepted current unit once, never each attempt.
- A valid QC pass promotes exact verified bytes to the project's Good folder.
  An evidenced fail returns the same unit to Penny with findings and a new
  attempt. A missing dependency is blocked, not an invented defect.
- Preserve exact revisions and previous evidence; reject stale or duplicate
  transitions; recover after restart. Never publish externally without approval.
- Fullscreen Chromium layout, no scrolling; preserve existing runtime services.

## Data and state contract (proposed v1)

The trusted MacBook adapter derives a bounded snapshot from Hermes, approved
project manifests, actual runtime checkpoints and validated QC results.
The projection is read-only, not a second queue or writable task store.

| Record | Fields |
|---|---|
| Project | project_id, title, manifest_revision, total_units, contract_id, contract_version |
| Unit | project_id, unit_id, ordinal, title, Hermes task_id, revision, attempt, state |
| Operation | unit_id, task_id, revision, agent, run_id, operation, completed_steps, total_steps, sampled_at |
| Review | unit_id, review_id, revision, verdict, result_sha256, evidence_ref, findings |
| Artifact | unit_id, revision, manifest_sha256, artifact_sha256, relative_path |

Project manifests come from approved project definitions, not from counting
visible queue cards. Large projects (300+ units) need aggregate counts and
bounded windows, not a larger unbounded SSH payload. Existing production v1
exports only task metadata and caps task lists at 200. Do not claim per-page
progress, exact review reasons or verified artifact acceptance from that feed.

## State and lifecycle

queued -> building -> awaiting_review -> inspecting -> approved
                                     inspecting -> rework -> building
Any nonterminal operation may become blocked; resume only when the cause
changes. Rework references the rejected revision and validated finding IDs.
An independently approved correction budget limits attempts. No guessed cap,
automatic retries forever or arbitrary task-provided commands.

Hermes' existing review/change-request operations are used once their exact
interfaces and authorization are verified. Persist result before transition;
reconcile state on restart. Artifact promotion must be restricted to approved
project roots, check exact bytes, refuse symlinks and overwrite conflicts,
and be idempotent. A producer cannot write directly into Good or self-approve.
The Good directory is a local acceptance destination, not release authorization.
Storage paths and permissions remain to be selected/qualified.

## Status semantics

| State | Color | Evidence |
|---|---|---|
| thinking | blue | Fresh profile-specific model-processing evidence |
| working | green | Fresh profile-specific tool/production execution evidence |
| inspecting | purple | Fresh actual QC inspection heartbeat |
| idle | gray | Confirmed terminal/idle runtime and no active assignment |
| blocked | amber | Explicit blocked operation or exhausted correction budget |
| down | red | Explicit gateway parked/down |
| unknown | slate | Missing/stale/ambiguous evidence |

Gateway online is connectivity only. A running assignment without fresh runtime
evidence is labeled assigned, not thinking. A supervised QC examination is
inspection activity, not product acceptance. Show its result separately.
No percentages based on elapsed time alone or fabricated interpolation.
Progress is completed tool steps / known total steps (or actual generator
progress); if no denominator is available, show stage/elapsed time instead.
Project progress is accepted unique units / approved manifest total.

## Integration order

1. Preserve working kiosk and display actual Hermes lanes and assigned task
   names. Move health to compact footer. Unknown values stay unavailable.
2. Obtain actual Hermes review/claim/transition interfaces and approved
   project manifest. Add trusted unit and operation telemetry; keep size bounds.
3. Qualify profile inspection, deterministic runner, final evidence gate,
   authenticated reviewer identity, idempotent correction/promotion.
4. Run one real small project with a seeded defect, rework, pass and restart;
   verify Good folder contents, dashboard transitions and exact findings.
5. Exercise large manifests and actual configured Penny/QC MacBook resource contention; serialize competing workloads until concurrent execution is qualified.
   Do not commission on mock evidence alone.

## Unattended headless kiosk acceptance (owner requirement)

The display is an always-on, hands-free production monitor. No routine click,
scroll, keyboard, tab selection or browser refresh is permitted. Automatically
follow the active project and rotate bounded overflow without hiding the active
unit. Prefer one stable screen with large readable text and color plus labels.
Keep diagnostics secondary; never navigate away from production automatically
just because a source is missing.

- Preserve the existing Cage/Chromium fullscreen service, boot behavior and
  display configuration. Verify actual service restart policy and screen idle
  settings before claiming unattended recovery or disabled sleep.
- Current collection cadence is approximately 10 seconds; browser polling is
  five seconds after each completed request, with a four-second request timeout.
  Render from validated evidence, not a simulated progress timer. No LLM calls
  are needed for dashboard refresh. Show actual source age, not render time.
- A failed or stale read must invalidate live activity claims and retry
  automatically. A render exception must not stop the polling loop. Recovery
  must use the next valid snapshot without interaction.
- Verify on the actual target: boot straight into fullscreen, watch both agents
  change state and a task move through lanes, rotate long queues automatically,
  simulate telemetry loss/recovery without stopping AI services, restart the
  kiosk and verify recovery. Measure source-to-visible latency with timestamps;
  do not claim a hard latency bound before measurement. Test a longer unattended
  run including display power management and browser/process recovery.
- No new scheduler, no write access from the browser, no model reload, and no
  dependency on NucBox inference. Never infer a transition, approval, or progress
  from a refresh event.

## MacBook QC handoff planner (implementation candidate)

`penny/qc/handoff.py` reuses the complete evidence gate with explicitly
selected MacBook worker identity `qc`. The trusted adapter must supply an
authoritative review snapshot: canonical current request digest, state token
(fencing/CAS), used correction count and owner-approved correction limit,
plus reconciled applied receipt when available. The planner returns immutable
action proposals, never writes task or artifact state.

- `prepare_promotion`: exact verified pass; Good folder promotion and scheduler
  completion remain separate guarded operations.
- `request_changes`: evidenced defect, finding IDs and remaining correction
  budget. New revision must be reviewed independently.
- `block`: missing evidence or correction budget, or exhausted budget. Preserve
  actual findings and limitations; do not falsely record a product failure.
- `noop`: exact prior result already applied and reconciled; conflicting
  receipt or changed submission is rejected.

The actual Hermes adapter must verify the state token again atomically before
effects, resolve findings from the immutable result, persist/reconcile the
receipt, and enforce independent authority. This pure candidate cannot prove
that Hermes supports the required atomic operations. No scheduler or files
are mutated by its tests. Authentication, receipt durability, restricted
artifact promotion and live correction remain outstanding.
