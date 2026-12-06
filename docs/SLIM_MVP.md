# Project Penny — v2.1-slim implementation scope

Status: owner-directed immediate scope, not commissioned. Supersedes the
clean-runtime Q0–Q9 qualification stack for the first deliverable. Preserve
the Constitution, owner authority, independent evidence requirements and
existing history. The longer roadmap remains deferred until P01 is accepted.

## Objective

One real deliverable through Hermes, Penny, independent QC, correction if
needed, and exact-byte promotion to Good. One board, one dispatcher, one
task at a time. MacBook Ollama penny:latest, loopback only. NucBox read-only
display/storage, not a second inference requirement.

## Data and state

The existing Hermes card owns the task ID, approved workspace and state.
Every new card specifies an absolute canonical dir workspace. Retain task/run
identity, source URL and retrieval date, exact edition, owner-supplied reference
key, approved DoD and check IDs, submitted revision and SHA-256, saved check
output, independent QC receipt, owner-specified correction limit and accepted
byte digest. No guessed numbers, no model-generated approval.

Approved -> dispatched -> contained producer -> immutable submission ->
independent review -> pass or bounded rework -> Good -> owner spot check.
Infrastructure or missing reference evidence blocks acceptance; a failed
check is an actual defect. Preserve the existing receipt and revision gates.
Hermes remains sole scheduler. No public release is implied by Good.

## P01 finish line

Existing task t_15b3dc44 has an explicit dir workspace, verified on the Mac.
Exactly 31 verses, numbered in order, no changed words versus the approved
World English Bible edition. Reconcile the crossword answer key edition before
acceptance. Run count, numbering, per-verse SHA-256 against Chris's answer key,
whole-file digest. QC reruns checks itself and rejects hidden changed-word and
missing-verse cases, naming the affected verse. Penny cannot read hidden cases
or write Good. Owner checks one verse before MVP completion.

## Current narrow repair

The actual installed Hermes commit a6d60eda2aa6d0bf59189a79647ca8e35600a141
passes the claimed workspace to build_policy without cwd_explicit. The
terminal_uses_host_cwd predicate recognizes local and mounted Docker, not
Glassbox. This is a source-level explanation consistent with two actual
worker policies missing the project after a gateway restart; live causality
still requires proof. The proposed patch is
patches/hermes-a6d60eda-glassbox-kanban-cwd.patch. It adjusts only the validated
Glassbox Kanban terminal policy, not remote backends, plugin permissions,
process-wide environment or generated sandbox files. Native regressions
exercise saved/restored terminal policy, conflicting cwd, other backends
and missing workspace refusal. Run them before deployment. Then verify the
actual dispatched worker policy and audit, including positive project read/write
and negative protected/Good access. Do not rely on a preview.

Current installation and clean candidate are preserved. All business cards
stay blocked pending qualification. The isolated candidate has an unresolved
dependency environment; defer that rebuild. Separate standard macOS users
with restricted permissions remain fallback if Glassbox cannot reliably
provide producer/reviewer/Good separation. No unrestricted shell, policy
self-edit, spending, external communications or publishing.

## Remaining release blockers

- Native patch regression execution, actual worker containment and policy
  propagation, including settings isolation.
- Owner-approved edition-reconciled answer key and correction limit.
- Independent execution and receipt provenance; safe automatic review,
  correction and exact-byte Good promotion; first owner sample spot check.

Defer 24-hour tests, public product, payments, new models, new projects,
market discovery and dashboard polish until P01 is accepted. No retry of an
unchanged infrastructure failure.
