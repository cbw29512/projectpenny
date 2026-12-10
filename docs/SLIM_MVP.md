# Project Penny — v2.1-slim implementation scope

Status: historical first-deliverable qualification scope. The P01 WEB source
baseline v2 was independently accepted and exported on 2026-12-10. This file
preserves the original engineering path, not current release instructions.
See [current rollout tracker](profiles/COMPANY_ROLLOUT_TRACKER.md) and
[general production](profiles/GENERAL_PRODUCTION.md) for active work. The
old crossword edition reconciliation remains unresolved; do not reopen the
accepted baseline or rerun historical checks without new evidence.

## Objective

One real deliverable through Hermes, Penny, independent QC, correction if
needed, and exact-byte promotion to Good. One board, one dispatcher, one
task at a time. MacBook Ollama penny:latest, loopback only. The initial P01 check does not
require model inference: the deterministic reviewer runs against an independent
approved reference. The owner-corrected 2026-12-09 topology in
[Specialization](profiles/SPECIALIZATION.md) assigns Penny and independent QC
to MacBook, Research to NucBox, and Little Brother to NucBox. Hermes remains
the sole dispatcher. Use the existing local review route after independent
MacBook QC qualification and explicit protected-policy reconciliation. The
currently held P01 remote policy and its historical qualification are retained;
no silent fallback, scope change, task release or transfer of model scores.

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

Current installation and clean candidate are preserved. The existing P01 card
may run within its approved qualification scope; all other business cards stay
held unless their own approved workspace and independent review lane are ready. The isolated candidate has an unresolved
dependency environment; defer that rebuild. Separate standard macOS users
with restricted permissions remain fallback if Glassbox cannot reliably
provide producer/reviewer/Good separation. No unrestricted shell, policy
self-edit, spending, external communications or publishing.

## Native regression runner

Run scripts/qualify_native_glassbox.sh with the absolute path of the
existing Hermes Git checkout and its existing runtime Python interpreter.
The runner archives the pinned revision into a private disposable directory,
uses an empty HOME/HERMES_HOME, verifies source import origins, executes six
standard-library native probes and two unpatched Glassbox negative controls.
The installed interpreter lacks pytest; this is not the upstream pytest suite.
A dependency failure is not a successful regression. No live files, model,
board, gateway, permissions or configuration are changed. Preserve the
reported private logs. A pass qualifies source behavior only;
the actual dispatched worker containment remains an independent gate.

P01 source candidate is WEB Protestant ENGWEBP Genesis 1
(https://ebible.org/engwebp/GEN01.htm). Retain the existing required outputs
scripture/genesis-01.json, scripture/source-manifest.json and
reports/P01-verification.md. The crossword edition and independent owner
reference still need reconciliation; no inferred approval. The recorded
task retry policy is separate from the approved QC correction budget.
The independent P01 CLI now requires `--source` (actual local HTML),
`--candidate`, `--reference`, `--output`, `--reference-sha256` and
`--source-sha256`. Both digests must be obtained independently of the producer.
The CLI refuses mismatched actual source bytes before writing any report. Its
pass is a deterministic finding only, not a QC receipt or edition reconciliation.

## Remaining release blockers

- Native Glassbox regression was reported passed on the pinned source; actual
  worker negative containment, policy propagation and settings isolation remain
  unverified. Positive reads/writes and existing outputs are not proof of isolation.
- Owner-approved edition-reconciled answer key and correction limit.
- Independent execution and receipt provenance; safe automatic review,
  correction and exact-byte Good promotion; first owner sample spot check.

Defer 24-hour tests, public product, payments, new models, new projects,
market discovery and dashboard polish until P01 is accepted. No retry of an
unchanged infrastructure failure.
