# Read-only production snapshot v1

This is a normalized projection, not a Hermes database schema. Adapter must verify installed CLI and authoritative run metadata before integration. All timestamps are UTC Unix seconds. A missing source is null, never zero or idle.

Snapshot: {schema_version:1, sampled_at:int, tasks:Task[], backlog:Planned[]|null}. Maximum 200 tasks and 200 planned cards per snapshot; overflow must be reported by adapter (do not silently truncate). Invalid or stale snapshots cannot present a live board.

Task fields:
- board, id, title, assignee: bounded nonempty strings. Composite board/id unique.
- status: normalized scheduler status string; unknown statuses route to Unknown.
- started_at, deadline_at: integer seconds or null; no derived deadline without actual runtime evidence.
- artifact_count: nonnegative integer or null; count detected deliverables, not raw tool calls.
- revision: immutable SHA-256 submission digest or Git commit SHA (40 or 64 lowercase hex), or null. Git revision must identify all reviewed deliverables; uncommitted output needs manifest digest.
- qc: null or {reviewer:string, revision:sha, verdict:"pass"|"fail"|"blocked", reviewed_at:int, evidence_ref:string}. Adapter must authenticate reviewer and verify immutable evidence before emitting QC. A different string alone does not prove independence; QC transport must enforce distinct authorized identities.
- backlog: null until its authoritative source is connected; otherwise approved unadmitted items {id,title}; no Hermes task status implied. Admission adapter must prevent duplicate planned/admitted presentation.

State projection:
- triage/todo/scheduled -> Backlog; ready -> Ready; running -> In progress; review -> QC; changes_requested/rework -> Rework; blocked/failed -> Blocked.
- done/completed -> Verified Done only with matching independent pass, otherwise Unverified. Failed/blocked QC verdict for matching revision -> Rework/Blocked for review or completed tasks. A running task remains running even if a previous review failed.
- Unknown statuses remain Unknown, never silently dropped.
- Snapshot fresh at most 45 seconds old, future tolerance 2 seconds. Fresh transport is not a recent event. Activity event projection is separate and must correlate task/run/session using actual records.
- Artifact count null means unavailable; zero means checked and none found. Never calculate a percentage without explicit required outputs.
- Backlog counts, admitted counts and verified Done counts are separate. No inference, mutation or release authorization from the dashboard.

This first projection uses one normalized sample timestamp. Integration must validate per-source freshness and set unavailable fields to null when a dependency fails, before constructing the sample. Retain raw legacy financial data separately. Do not expose private bodies, commands, model reasoning, credentials or unrestricted paths.
