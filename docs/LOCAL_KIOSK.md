# Private NucBox kiosk
Objective: physical screen shows real runtime state and committed business drafts,
without altering inference or exposing visitor messages. Use existing Cage/browser
after verifying the actual launcher; no assumption about its service identity.
Schema: migration 033 creates one read-only snapshot view with status, internal
task counts, safe active-task metadata, latest hourly decision and up to five
structured business candidates or inert workshop prototypes. No raw prompts,
visitor text, fences, credentials, financial data or private reasoning.
A dedicated NOINHERIT login receives CONNECT, schema USAGE and SELECT on
kiosk_snapshot only. The owner-created security-barrier view supplies projection.
Run server as a separate unprivileged OS identity, root-owned code and private
config. Bind only 127.0.0.1:18787; do not forward the port or publish to Netlify.
Local users can read the display, so this is a private-room screen, not an
authenticated admin console. Model-generated fields remain untrusted private
drafts. Use textContent, no HTML injection, no remote assets, no mutating routes.
Poll every two seconds after each completed fetch; mark offline/stale on failure.
No new inference, no changes to Guardian or worker; existing non-streaming model
transport is preserved. Output becomes visible after fenced commit, not token by
token. Thought cloud uses deterministic, evidence-based first-person commentary only.
Migration 034 adds the latest independently recorded experiment measurement.
Facial expressions represent observed operational states, not consciousness.
Task success is distinct from a valid artifact, experiment success and revenue.
Recent measured wins may celebrate; missed targets acknowledge the count and
request evidence review without inventing a cause or claiming a learned lesson.
Idle, stale, paused and uncertain states cannot manufacture new progress.
No random emotional changes or unsupported commentary. Existing memory review
must independently verify any lesson before it becomes durable business memory.
Acceptance: disposable DB privacy tests, dedicated role permission check, HTTP
loopback tests, real kiosk launch/restart and observed idle/working/result states.
No production deployment or automatic kiosk switch from this code change.

## Permanent personality in the activity feed
Penny is witty, snarky, humorous and relentlessly optimistic about her mission.
Use self-directed or situational humor, never insults, blame or pressure on
supporters. Treat optimism as a commitment to keep improving, not a prediction
of guaranteed income, recovery or success. Every reaction must preserve the
observed facts, uncertainty and required next gate. No jokes may hide a blocker,
missed target or unreviewed result. The pinned model identity remains unchanged.

## Workshop setback diagnostics
The trusted SSH workshop `diagnose TASK_ID` command reports the stored output's
current validation result, artifact presence, output digest and bounded operator
audit facts without showing raw content. A stop within the completion window is
evidence of a possible pause race, not a certified historical cause: timestamps
are second-resolution. New worker logs identify staging rejection categories.
Never clear the safety gate or silently reconstruct an unstaged artifact.
Wait for the supervised oneshot inference cycle to finish before pausing for
review; the temporary uncertainty marker is expected during active inference.

## Private financial display (071)
Existing snapshot view now includes only Penny ledger aggregates in integer USD
cents, excluding founder-only entries and evidence metadata. Empty ledger is
null, never invented zero. Costs include payment fees; cash is recorded,
not reconciled or authorized to spend. Stale snapshots are labeled. Existing
read-only kiosk role and office artwork retained. CI and physical display
verification required before installation.

## Fixed HDMI viewport
The page never scrolls; the recent business feed alone advances every eight
seconds when it overflows. A changed snapshot resets it to newest first;
identical polling does not interrupt the rotation. Offline state freezes feed.
Current projection is limited to five recent business tasks, not visitor chat
or a full day history. Product output is a clipped preview. Physical resolution
and layout must be checked on the monitor. Restart the confirmed HDMI browser
launcher after swapping kiosk assets; no runtime or database migration needed.

## Live V4 installation notes
Maker photograph confirms the fixed V4 dashboard displays the enlarged Think
journal, candidate, rankings and empty financial state. Live API reported 17
Think events, two ranked business roots (zero measured wins), one pending draft.
The physical test was a visual check, not a long-running stability test.
Migration 079 introduced a nested view owned by postgres while kiosk_snapshot
is owned by penny_rehearsal on the live machine. The snapshot owner needs SELECT
on business_performance_rank; grant that specific privilege to the actual
snapshot owner, never blanket privileges or a direct grant to penny_kiosk.
Verify the actual restricted login and HTTP snapshot before replacing assets.
Protected assets under /opt require sudo for directory checks; do not loosen DAC.
Following the photograph review, distinguish historical planner decisions from
current runtime status and display pending drafts separately inside Scrum.
No new schema or production installation required for these presentation fixes.


## Dual-brain command center: first evidence slice (108)
Maker requires the existing physical display to show real work, outcomes,
learning and money. The current CSS hid the populated recent business
activity feed. Restore it alongside rankings; show failed task counts, active
approved knowledge, unresolved in-window candidates (exclude already reviewed
or purged records), recall attempts, selected records and last recall time.
All are aggregate evidence from the same read-only snapshot; no memory text,
reviewer IDs, fences, model reasoning, new poller or inference. A recall is
selection, not proof of application or improvement. Old snapshots explicitly
show unavailable learning evidence; failed refresh marks the new fields stale.
The existing owner receives only necessary SELECT dependencies, not the kiosk
reader. Physical display fit at actual HDMI resolution remains to be verified.

Next integration: retain local Qwen3 14B on 11434, use MacBook Qwen3.8 27B
through restricted loopback tunnel 21434 for explicitly authorized complex
private tasks. One existing scheduler, Guardian, identity and PostgreSQL
memory. Record trusted route/model digest, task stage, relevant reviewed
memory selection and actual result; show them only from durable evidence,
never assume that a connected model performed a task. Preserve scoped recall,
member privacy, financial approvals and fail-closed uncertainty. Do not
auto-fallback after a possibly executed request. Existing task/lease limits
need review for advanced reasoning before changing them. No second worker
or agent framework, no new hardware tuning, no website or spend.
Host report 2026-12-02: tunnel active; 27B loaded at 256K and 100% GPU;
backup restored and nine critical tables matched; one active lesson and
zero recall events. These are Maker-supplied host observations, not CI or
proof of dual-model production operation. Automatic recall, routing and
identity evaluation remain open; no production activation in this slice.

## Physical command-center layout
The Maker approved the neon desk concept and requested actual NucBox data,
not a static image. Reuse the existing expressive scene for this candidate;
the detailed concept artwork is not yet integrated. Separate last delivered
reviewed speech from evidence-based decision summary. The queue shows at most
eight real internal rows in submission order, explicitly not dispatch order.
Exclude visitor text and raw payloads. Status derives from current leases,
trusted task category, safety gates and actual pending review, not generated
thoughts. Preserve mission accounting, ranks, mailbox, work board and learning
counts. Unrecorded model assignment remains unrecorded; no fake health.
A workflow context correction moves the PostgreSQL service ID into step env
so the archive rehearsal can actually run. No live deployment authorized by
this commit. Physical fit, exact-head CI, existing deployed migration inventory
and restricted role rehearsal remain gates.
