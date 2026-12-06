# Research and owner attention on the Penny command center

Status: staged read-only UI; live feed producers and deployment qualification
are still outstanding. No new task authority, scheduler, or public endpoint.

## Data and state

The existing local /api/brains response may include research, an optional
penny-research-status/v1 checkpoint. Fields: run_id, state (running, blocked,
submitted, leads_only, failed, idle), sampled_at and started_at (UTC epoch
seconds), assignment, model, phase, tool_calls and sources (nonnegative
integers or null), proposals (null or up to ten entries). A proposal has id,
title, summary, source_count (integer or null), status (unreviewed or
leads_only). The source is an observed collector checkpoint, not the model's
prose, a fabricated percentage, or a resident-model check. A running
checkpoint expires after 30 seconds. Terminal checkpoints are historical.
Only safe display metadata is exported; full reports and source evidence stay
in the existing private archive.

NucBox Suggestions is a read-only projection of the same private proposal
records delivered to Penny. Keep stable IDs, source evidence and QC findings.
Penny evaluates evidence-backed proposals after independent research QC.
Do not infer acceptance from an agent's claim or automatically create tasks
from a suggestion. The existing Hermes board remains authoritative for admitted
work. Record selections/rejections with proposal ID and task identity.

The existing /api/hermes response may include owner_escalations, an optional
penny-owner-escalations/v1 checkpoint with sampled_at and items. Each item has
board, task_id, reason, attempted, owner_action, evidence_ref, updated_at and
reason_type (authority_required, recovery_exhausted, missing_owner_input).
It must refer to a genuinely blocked card from the same current board.
The transport must validate safe fields and authenticate the source. Expire
the snapshot after 45 seconds; missing information is unknown rather than zero.
A closed or resumed task must disappear from the unresolved owner list.

## Recovery and escalation

Each specialist owns recovery within its authority. On a failure, identify the
observed cause, consult the current contract and previous attempts, apply an
authorized bounded reversible correction and verify it. Do not retry an unchanged
failure. If the correction succeeds, resume work and preserve the record.
If required permissions, approvals, missing owner inputs or exhausted recovery
limits prevent progress, preserve the evidence and record the exact owner
action. Do not try a forbidden repair just to satisfy an attempted-recovery
requirement; record why a safe repair cannot be attempted. Ordinary QC defects
go to the assigned producer, not Chris. Pending review is not a blocker.
Continue other eligible authorized work through Hermes when possible.
The red panel contains unresolved explicit owner actions, not all blocked
tasks. Never hide other blocked cards or pretend missing escalation data is clear.
The standalone R001 pilot has no board identity and cannot be automatically
admitted or escalated as a board task; its blocked state appears in Research
when a qualified local collector publishes it.

## Visibility

Show each specialist's assigned work, observed current/last tool or inspection
stage, model identity where available, elapsed time and actual counts.
Keep current task distinct from model residency and historical activity.
No raw chain of thought, credentials, private source content or unrestricted
log streaming. No inferred progress or fabricated revenue. The new Research
card, NucBox Suggestions and red Needs Chris panel coexist with existing
Penny/QC cards, business metrics and production floor.

## Qualification

Run all kiosk Node regressions, check static routes and rendered layout on
the actual physical viewport. Inspect the existing local API server and
collectors before extending their schemas; preserve the Mac exporter, current
services, and rollback copies. Test live running, terminal blocked, stale,
unavailable, malformed, owner escalation and resolved cases. Confirm proposal
identity across private intake and read-only view. Until these pass, the UI
is a candidate, not a commissioned handoff or live escalation system.
